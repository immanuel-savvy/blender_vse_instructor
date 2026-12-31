"""GodProtocol bridge for the Blender-native geometry package."""

from __future__ import annotations

import asyncio
import concurrent.futures
import inspect
import queue
import threading

import bpy
from godprotocol_vm import ArrayValue, Storage, TwainValue

from .. import primitives


class BlenderMainThreadDispatcher:
    def __init__(self, runtime):
        self.runtime = runtime
        self.main_thread_id = threading.main_thread().ident
        self._pending = queue.Queue()
        self._closed = False

    async def call(self, callback, *args, **kwargs):
        if self._closed:
            raise RuntimeError("The Blender native dispatcher is closed")

        if threading.get_ident() == self.main_thread_id:
            result = callback(*args, **kwargs)
            return await result if inspect.isawaitable(result) else result

        completion = concurrent.futures.Future()
        self._pending.put((completion, callback, args, kwargs))
        return await asyncio.wrap_future(completion)

    def drain(self):
        if threading.get_ident() != self.main_thread_id:
            raise RuntimeError("Blender operations must be dispatched from the main thread")

        while True:
            try:
                completion, callback, args, kwargs = self._pending.get_nowait()
            except queue.Empty:
                return

            if completion.cancelled():
                continue

            try:
                result = callback(*args, **kwargs)
            except Exception as error:
                completion.set_exception(error)
                continue

            if inspect.isawaitable(result):
                task = self.runtime._ensure_loop().create_task(result)
                task.add_done_callback(
                    lambda completed, future=completion: self._complete(future, completed)
                )
            else:
                completion.set_result(result)

    @staticmethod
    def _complete(completion, task):
        if completion.done():
            return
        try:
            completion.set_result(task.result())
        except asyncio.CancelledError as error:
            completion.set_exception(error)
        except Exception as error:
            completion.set_exception(error)

    def close(self):
        self._closed = True
        while True:
            try:
                completion, _callback, _args, _kwargs = self._pending.get_nowait()
            except queue.Empty:
                return
            if not completion.done():
                completion.set_exception(
                    RuntimeError("The Blender native dispatcher was closed")
                )


class NativeCallableValue(Storage):
    type_name = "native_callable"

    def __init__(self, bridge, callback, account):
        self.bridge = bridge
        self.callback = callback
        self.name = getattr(callback, "__name__", type(callback).__name__)
        super().__init__(
            None,
            account,
            config={
                "type": "function",
                "name": self.name,
            },
        )

    async def invoke(self, arguments=None, **_options):
        return await self.bridge.invoke(self.callback, *(arguments or []))

    def __call__(self, *arguments):
        return self.invoke(arguments)

    async def literal(self, **_options):
        return "[Native callable {}]".format(self.name)


class NativePrimitiveValue(Storage):
    type_name = "blender_native_instance"

    def __init__(self, bridge, target, account):
        self.bridge = bridge
        self.target = target
        class_name = type(target).__name__
        class_id = "{}.{}".format(type(target).__module__, class_name)
        config = {
            "type": "instance",
            "name": class_name,
            "cls": class_id,
            "properties": {},
            "methods": {},
        }
        super().__init__(target, account, config=config)
        self.type = "instance"
        self.methods.update(self._declared_methods(target))

    @staticmethod
    def _declared_methods(target):
        methods = {}
        for owner in type(target).__mro__:
            for name, member in owner.__dict__.items():
                if name.startswith("_"):
                    continue
                if callable(member) or isinstance(member, (classmethod, staticmethod)):
                    methods[name] = {
                        "args": [],
                        "ret": ["result", "object"],
                    }
        if hasattr(target, "__len__"):
            methods.setdefault("len", {
                "args": [],
                "ret": ["length", "number"],
            })
        return methods

    async def literal(self, **_options):
        if isinstance(self.target, dict):
            return repr(self.target)
        return "[Instance {}]".format(type(self.target).__name__)

    async def to_address(self):
        raise TypeError(
            "Live Blender-native instances cannot be persisted by the VM store"
        )

    async def get(self, name):
        if isinstance(name, int) and not isinstance(name, bool):
            async def read_item():
                self.bridge._validate_blender_id(self.target)
                return self.bridge.wrap(self.target[name])

            return await self.bridge.dispatcher.call(read_item)
        if not isinstance(name, str) or name.startswith("_"):
            raise AttributeError("Native instances expose only public named properties")
        if isinstance(self.target, dict):
            async def read_key():
                self.bridge._validate_blender_id(self.target)
                return self.bridge.wrap(self.target[name])

            return await self.bridge.dispatcher.call(read_key)
        return await self.bridge.read_member(self.target, name)

    async def set(self, name, value):
        if not isinstance(name, str) or name.startswith("_"):
            raise AttributeError("Native instances expose only public named properties")

        def assign():
            self.bridge._validate_blender_id(self.target)
            if isinstance(self.target, dict):
                self.target[name] = self.bridge.unwrap(value)
                return self.bridge.wrap(self.target[name])
            try:
                getattr(self.target, name)
            except AttributeError as error:
                raise AttributeError(
                    "{} has no public property {!r}".format(
                        type(self.target).__name__, name
                    )
                ) from error
            setattr(self.target, name, self.bridge.unwrap(value))
            return self.bridge.wrap(getattr(self.target, name))

        return await self.bridge.dispatcher.call(assign)

    async def call(self, method, *args):
        if not isinstance(method, str) or method.startswith("_"):
            raise AttributeError("Native instances expose only public methods")

        if method == "len":
            async def get_length():
                self.bridge._validate_blender_id(self.target)
                if not hasattr(self.target, "__len__"):
                    raise AttributeError(
                        "{} does not implement a collection length".format(
                            type(self.target).__name__
                        )
                    )
                return len(self.target)

            return await self.bridge.dispatcher.call(get_length)

        return await self.bridge.call_member(self.target, method, args)


class CallableNativePrimitiveValue(NativePrimitiveValue):
    def __call__(self, *args):
        return self.bridge.invoke(self.target, *args)


class NativeClassBinding:
    def __init__(self, bridge, primitive_type):
        self.bridge = bridge
        self.primitive_type = primitive_type
        self.__name__ = primitive_type.__name__

    async def __call__(self, *args):
        async def construct():
            native_args = [self.bridge.unwrap(value) for value in args]
            instance = self.primitive_type(*native_args)
            if inspect.isawaitable(instance):
                instance = await instance
            self.bridge._remember_scene_instance(instance)
            if isinstance(instance, primitives.Mesh):
                self.bridge._attach_to_active_scene(instance)
            return self.bridge.wrap(instance)

        return await self.bridge.dispatcher.call(construct)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        member = getattr(self.primitive_type, name)
        if callable(member):
            async def invoke_class_member(*args):
                return await self.bridge.call_class_member(
                    self.primitive_type,
                    name,
                    member,
                    args,
                )

            return self.bridge.wrap_callable(invoke_class_member)
        return self.bridge.wrap(member)

    def __repr__(self):
        return "<native class {}>".format(self.primitive_type.__name__)


class BlenderPrimitiveBridge:
    def __init__(self, runtime, account):
        self.runtime = runtime
        self.account = account
        self.dispatcher = BlenderMainThreadDispatcher(runtime)
        self._values = {}
        self._classes = {}
        self._scenes = {}

    def wrap_callable(self, callback):
        return NativeCallableValue(self, callback, self.account)

    def wrap(self, value):
        if value is None or isinstance(value, (bool, int, float, complex, str, bytes)):
            return value
        if isinstance(value, (Storage, NativeClassBinding)):
            return value
        if isinstance(value, type):
            identity = id(value)
            cached = self._classes.get(identity)
            if cached is not None and cached[0] is value:
                return cached[1]
            binding = NativeClassBinding(self, value)
            self._classes[identity] = (value, binding)
            return binding
        if inspect.ismethod(value) or inspect.isfunction(value) or inspect.isbuiltin(value):
            return self.wrap_callable(value)
        if type(value) is dict:
            return TwainValue(
                {key: self.wrap(item) for key, item in value.items()},
                self.account,
            )
        if isinstance(value, list):
            return ArrayValue([self.wrap(item) for item in value], self.account)
        if isinstance(value, tuple):
            return ArrayValue([self.wrap(item) for item in value], self.account)
        identity = id(value)
        cached = self._values.get(identity)
        if cached is not None and cached[0] is value:
            return cached[1]
        wrapper_type = (
            CallableNativePrimitiveValue
            if callable(value)
            else NativePrimitiveValue
        )
        wrapped = wrapper_type(self, value, self.account)
        self._values[identity] = (value, wrapped)
        self._remember_scene_instance(value)
        return wrapped

    def unwrap(self, value):
        if isinstance(value, NativePrimitiveValue):
            return value.target
        if isinstance(value, NativeCallableValue):
            return value
        if isinstance(value, NativeClassBinding):
            return value.primitive_type
        if isinstance(value, ArrayValue):
            return [self.unwrap(item) for item in value.value]
        if isinstance(value, TwainValue):
            return {key: self.unwrap(item) for key, item in value.value.items()}
        if isinstance(value, list):
            return [self.unwrap(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.unwrap(item) for item in value)
        if type(value) is dict:
            return {key: self.unwrap(item) for key, item in value.items()}
        return value

    async def invoke(self, callback, *args):
        async def invoke_and_wrap():
            native_args = [self.unwrap(value) for value in args]
            result = callback(*native_args)
            if inspect.isawaitable(result):
                result = await result
            return self.wrap(result)

        return await self.dispatcher.call(invoke_and_wrap)

    async def read_member(self, target, name):
        def read():
            self._validate_blender_id(target)
            try:
                value = getattr(target, name)
            except AttributeError as error:
                raise AttributeError(
                    "{} has no public property {!r}".format(
                        type(target).__name__, name
                    )
                ) from error
            return self.wrap(value)

        return await self.dispatcher.call(read)

    async def call_member(self, instance, method, args):
        async def invoke():
            self._validate_blender_id(instance)
            target = getattr(instance, method, None)
            if not callable(target):
                raise AttributeError(
                    "{} has no callable method {!r}".format(
                        type(instance).__name__, method
                    )
                )
            cleanup_meshes = self._cleanup_targets(instance, method, args)
            cleanup_primitives = self._cleanup_primitives(
                instance,
                method,
            )
            native_args = [self.unwrap(value) for value in args]
            result = target(*native_args)
            if inspect.isawaitable(result):
                result = await result
            if method == "delete" and isinstance(instance, primitives.Mesh):
                if instance._scene is not None:
                    instance._scene.remove(instance)
            self._reset_mesh_references(
                cleanup_primitives,
                clear_scene=(
                    isinstance(instance, primitives.Scene)
                    and method == "clear"
                ),
            )
            self._remove_orphaned_meshes(cleanup_meshes)
            return self.wrap(result)

        return await self.dispatcher.call(invoke)

    async def call_class_member(self, primitive_type, method, callback, args):
        async def invoke():
            cleanup_meshes = []
            cleanup_primitives = []
            if primitive_type is primitives.Scene and method == "prepare":
                scene_name = self.unwrap(args[0]) if args else "Scene"
                scene_data = bpy.data.scenes.get(scene_name)
                if scene_data is not None:
                    cleanup_meshes = self._mesh_data(list(scene_data.objects))
                    cleanup_primitives = self._tracked_meshes_for_scene(scene_data)
            native_args = [self.unwrap(value) for value in args]
            result = callback(*native_args)
            if inspect.isawaitable(result):
                result = await result
            self._reset_mesh_references(cleanup_primitives, clear_scene=True)
            self._remove_orphaned_meshes(cleanup_meshes)
            return self.wrap(result)

        return await self.dispatcher.call(invoke)

    def _remember_scene_instance(self, value):
        if isinstance(value, primitives.Scene):
            data = value.data
            self._scenes[id(data)] = (data, value)

    def _active_scene(self):
        data = bpy.context.scene if bpy.context else None
        if data is None:
            raise RuntimeError("No active Blender scene is available")
        cached = self._scenes.get(id(data))
        if cached is not None and cached[0] is data:
            return cached[1]
        scene = primitives.Scene(data)
        self._scenes[id(data)] = (data, scene)
        return scene

    def _attach_to_active_scene(self, primitive):
        scene = self._active_scene()
        scene.auto_draw = True
        scene.add(primitive)

    @staticmethod
    def _mesh_data(objects):
        if objects is None:
            return []
        if not isinstance(objects, (list, tuple, set)):
            objects = [objects]
        return [
            obj.data
            for obj in objects
            if isinstance(obj, bpy.types.Object)
            and obj.type == "MESH"
            and obj.data is not None
        ]

    @staticmethod
    def _remove_orphaned_meshes(meshes):
        seen = set()
        for mesh in meshes:
            if id(mesh) in seen:
                continue
            seen.add(id(mesh))
            try:
                if mesh.users == 0 and bpy.data.meshes.get(mesh.name) is mesh:
                    bpy.data.meshes.remove(mesh)
            except ReferenceError:
                continue

    def _cleanup_targets(self, target, method, args):
        if isinstance(target, primitives.Scene):
            if method == "clear":
                return self._mesh_data(list(target.data.objects))
            if method == "remove" and args:
                primitive = self.unwrap(args[0])
                drawn = target._draw_context.get(primitive)
                return self._mesh_data(drawn)
        if isinstance(target, primitives.DrawContext):
            if method == "clear":
                drawn = list(target.drawn.values())
                return [
                    mesh
                    for objects in drawn
                    for mesh in self._mesh_data(objects)
                ]
            if method == "remove" and args:
                return self._mesh_data(target.get(self.unwrap(args[0])))
        if method == "delete" and isinstance(target, primitives.Mesh):
            scene = target._scene
            drawn = scene._draw_context.get(target) if scene is not None else None
            return self._mesh_data(drawn)
        return []

    def _cleanup_primitives(self, target, method):
        if isinstance(target, primitives.Scene) and method == "clear":
            return self._unique_meshes(
                [
                    *target._primitives.values(),
                    *self._tracked_meshes_for_scene(target.data),
                ]
            )
        if isinstance(target, primitives.DrawContext) and method == "clear":
            meshes = [
                mesh
                for _data, scene in self._scenes.values()
                if scene._draw_context is target
                for mesh in scene._primitives.values()
            ]
            meshes.extend(
                mesh
                for mesh, _wrapper in self._values.values()
                if isinstance(mesh, primitives.Mesh)
                and mesh.draw._context is target
            )
            return self._unique_meshes(meshes)
        return []

    def _tracked_meshes_for_scene(self, scene_data):
        cached = self._scenes.get(id(scene_data))
        scene_meshes = (
            list(cached[1]._primitives.values())
            if cached is not None and cached[0] is scene_data
            else []
        )
        scene_meshes.extend(
            mesh
            for mesh, _wrapper in self._values.values()
            if isinstance(mesh, primitives.Mesh)
            and mesh._scene is not None
            and mesh._scene.data is scene_data
        )
        return self._unique_meshes(scene_meshes)

    @staticmethod
    def _unique_meshes(meshes):
        return list({id(mesh): mesh for mesh in meshes}.values())

    @staticmethod
    def _reset_mesh_references(meshes, clear_scene=False):
        for mesh in meshes:
            mesh._blender_object = None
            if clear_scene:
                mesh._scene = None

    def _validate_blender_id(self, target):
        data_collection = None
        if isinstance(target, bpy.types.Object):
            data_collection = bpy.data.objects
        elif isinstance(target, bpy.types.Mesh):
            data_collection = bpy.data.meshes
        elif isinstance(target, bpy.types.Scene):
            data_collection = bpy.data.scenes
        if data_collection is None:
            return
        try:
            is_valid = data_collection.get(target.name) is target
        except ReferenceError as error:
            raise ReferenceError("The Blender datablock reference is no longer valid") from error
        if not is_valid:
            raise ReferenceError("The Blender datablock reference is no longer valid")

    async def register(self):
        names = {}
        for primitive_type in primitives.__all__:
            primitive_class = getattr(primitives, primitive_type)
            if not isinstance(primitive_class, type):
                continue
            names[primitive_type] = self._classes.get(id(primitive_class), (None, None))[1]
            if names[primitive_type] is None:
                names[primitive_type] = NativeClassBinding(self, primitive_class)
                self._classes[id(primitive_class)] = (
                    primitive_class,
                    names[primitive_type],
                )

        for name, binding in names.items():
            current = await self.account.vm.callable(name)
            if current is not None:
                existing = current.get("callable")
                if isinstance(existing, NativeClassBinding) and existing.bridge is self:
                    continue
                raise ValueError(
                    "Cannot register Blender primitive {!r}: "
                    "the native callable name is already in use".format(name)
                )
            self.account.vm.set(name, binding)

    def close(self):
        self.dispatcher.close()
        self._values.clear()
        self._classes.clear()
        self._scenes.clear()


async def register_primitives(runtime, account):
    bridge = BlenderPrimitiveBridge(runtime, account)
    await bridge.register()
    return bridge

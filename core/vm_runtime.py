import asyncio
import time

import bpy

from .logger import Logger


class BlenderTimer:
    """Timer adapter that schedules VM clock waits through bpy.app.timers."""

    def __init__(self, runtime):
        self.runtime = runtime

    def now(self):
        return time.monotonic() * 1000

    async def sleep(self, delay):
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        delay_seconds = max(0.001, float(delay) / 1000)

        def wake():
            if not future.done():
                future.set_result(None)
            self.runtime.pump()
            return None

        bpy.app.timers.register(wake, first_interval=delay_seconds)
        await future


class VMRuntime:
    def __init__(self):
        self.loop = None
        self.manager = None
        self.account = None
        self.timer = None
        self.primitive_bridge = None
        self.initializing_task = None
        self._execution_tasks = set()
        self._poll_registered = False
        self._closed = False

    @property
    def is_executing(self):
        return bool(self._execution_tasks)

    def _ensure_loop(self):
        if self.loop is None:
            try:
                self.loop = asyncio.get_event_loop()
            except RuntimeError:
                self.loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self.loop)
        return self.loop

    def pump(self):
        loop = self._ensure_loop()
        if loop.is_running():
            return
        if self.primitive_bridge is not None:
            self.primitive_bridge.dispatcher.drain()
        loop.run_until_complete(asyncio.sleep(0))
        if self.primitive_bridge is not None:
            self.primitive_bridge.dispatcher.drain()

    async def _wait(self, duration=0):
        if self.timer is None:
            raise RuntimeError("Blender VM timer is not initialized")
        await self.timer.sleep(max(0, float(duration)))

    def _poll(self):
        if self._closed:
            return None
        self.pump()
        return 0.01

    def start(self):
        self._closed = False
        loop = self._ensure_loop()
        if self.manager is not None:
            Logger.info("VM runtime is already initialized")
            return

        if not self._poll_registered:
            bpy.app.timers.register(self._poll, first_interval=0.01)
            self._poll_registered = True

        if self.initializing_task is None or self.initializing_task.done():
            self.initializing_task = loop.create_task(self._initialize())
            self.initializing_task.add_done_callback(self._task_done)

    async def _initialize(self):
        if self.manager is not None and self.account is not None:
            return
        try:
            from godprotocol_vm import Manager, register
        except ImportError as error:
            raise RuntimeError(
                "The extension is not installed with the bundled wheels"
            ) from error

        self.timer = BlenderTimer(self)
        self.manager = Manager(
            "blender-connectivity-test",
            timer=self.timer,
            logger=Logger,
        )
        self.account = await self.manager.add_account("blender-text-editor")
        register(self.account)
        self.account.vm.set(
            "wait",
            self._wait,
            [{"name": "duration", "position": 0}],
        )
        from .native_primitives import register_primitives

        self.primitive_bridge = await register_primitives(self, self.account)
        Logger.info("GodProtocol VM initialized")
        Logger.info(
            "Worker pool: {}".format(self.manager.get_worker_stats())
        )

    def run_source(self, source, path="text-editor.air"):
        loop = self._ensure_loop()
        task = loop.create_task(
            self._run_source(source, path)
        )
        self._execution_tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    async def _run_source(self, source, path):
        self.start()
        if self.initializing_task is not None:
            await self.initializing_task
        if self.manager is None or self.account is None:
            raise RuntimeError("Start the VM runtime before executing source")

        Logger.info("Compiling {}".format(path))
        modules = await self.account.parse({"codes": source, "path": path})
        if not modules:
            raise RuntimeError("The compiler returned no modules")

        await self.account.load({"sequence": modules, "path": path})
        Logger.info("Aircode module loaded")

        Logger.info("Executing complete Aircode module in VM")
        previous_stats = self.account.vm.last_execution_stats
        previous_execution_id = (
            previous_stats.get("execution_id")
            if previous_stats is not None
            else None
        )
        previous_tick_count = self.manager.tick_count
        try:
            result = await self.account.run({"config": modules[0]})
        finally:
            stats = self.account.vm.last_execution_stats
            if (
                stats is not None
                and stats.get("execution_id") != previous_execution_id
            ):
                clock_ticks = self.manager.tick_count - previous_tick_count
                Logger.info(
                    "VM execution stats: {} interpreter steps "
                    "(resolved Aircode nodes), {} cooperative yield(s), "
                    "{} GodProtocol clock tick(s), {:.3f} ms, {}".format(
                        stats["steps"],
                        stats["clock_yields"],
                        clock_ticks,
                        stats["elapsed_ms"],
                        "success" if stats["success"] else "failed",
                    )
                )
        from godprotocol_vm.datatypes import literal

        log_result = await literal(result)
        Logger.info("VM execution cycle returned: {!r}".format(log_result))
        return result

    def close(self):
        loop = self._ensure_loop()
        if self.manager is not None:
            task = loop.create_task(self._close())
            task.add_done_callback(self._close_done)
        else:
            self._close_done()

    async def _close(self):
        if self.manager is not None:
            await self.manager.close()
            Logger.info("GodProtocol VM closed")
        if self.primitive_bridge is not None:
            self.primitive_bridge.close()
            self.primitive_bridge = None
        self.manager = None
        self.account = None
        self.initializing_task = None

    def _close_done(self, task=None):
        if task is not None:
            self._task_done(task)
        self._closed = True
        if self._poll_registered:
            if bpy.app.timers.is_registered(self._poll):
                bpy.app.timers.unregister(self._poll)
            self._poll_registered = False

    def _task_done(self, task):
        self._execution_tasks.discard(task)
        try:
            task.result()
        except asyncio.CancelledError:
            Logger.warning("VM task cancelled")
        except Exception as error:
            Logger.error("{}: {}".format(type(error).__name__, error))


vm_runtime = VMRuntime()

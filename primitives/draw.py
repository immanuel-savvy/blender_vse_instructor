import bpy


class DrawContext:

    def __init__(self, collection=None):
        self.collection = (
            collection
            if collection is not None
            else bpy.context.scene.collection
        )

        self.drawn = {}
        self.materials = {}

    # TRACKING

    def register(self, geometry, objects):
        self.drawn[id(geometry)] = objects
        return objects

    def get(self, geometry):
        return self.drawn.get(id(geometry))

    def unregister(self, geometry):
        objects = self.drawn.pop(id(geometry), None)

        if getattr(geometry, "_blender_object", None) is not None:

            tracked = (
                objects
                if isinstance(objects, (list, tuple, set))
                else [objects]
            )

            if any(
                obj is geometry._blender_object
                for obj in tracked
            ):
                geometry._blender_object = None

        return objects

    def contains(self, geometry):
        return id(geometry) in self.drawn

    # OBJECT MANAGEMENT

    def remove(self, geometry):
        objects = self.unregister(geometry)

        if objects is None:
            return geometry

        if not isinstance(objects, (list, tuple, set)):
            objects = [objects]

        for obj in objects:
            if obj is not None and bpy.data.objects.get(obj.name) is obj:
                bpy.data.objects.remove(obj, do_unlink=True)

        return geometry

    def clear(self):
        for key in list(self.drawn.keys()):
            objects = self.drawn.pop(key)

            if not isinstance(objects, (list, tuple, set)):
                objects = [objects]

            for obj in objects:
                if obj is not None and bpy.data.objects.get(obj.name) is obj:
                    bpy.data.objects.remove(obj, do_unlink=True)

        return self

    def __len__(self):
        return len(self.drawn)

    def __repr__(self):
        return f"DrawContext(objects={len(self.drawn)})"


class Draw:

    def __init__(self, target):
        self.target = target
        self._context = None

    # DRAW INTERFACE

    def __call__(self, context=None):
        if self.target.is_deleted:
            return None

        if context is None:
            context = self._context or DrawContext()

        self._context = context

        if context.contains(self.target):
            obj = context.get(self.target)

            if not self.target.is_dirty:
                return obj

        return self.update()

    def update(self):
        if self.target.is_deleted:
            return None

        if self._context is None:
            self._context = DrawContext()

        context = self._context

        if context.contains(self.target):
            obj = context.get(self.target)

            if hasattr(self.target, "_collect_topology"):
                result = self.mesh(self.target, obj)
            else:
                self.apply_material(obj, self.target.material)
                result = obj

        else:
            result = self.target._draw(context)

            if not hasattr(self.target, "_collect_topology"):
                self.apply_material(result, self.target.material)

            context.register(self.target, result)

        self.target._mark_clean()

        return result

    # MATERIAL TRANSLATION

    def create_material(self, material):

        if material is None:
            return None

        key = id(material)

        if key in self._context.materials:
            native = self._context.materials[key]
        else:
            native = bpy.data.materials.get(material.name)

            if native is None:
                native = bpy.data.materials.new(material.name)

            self._context.materials[key] = native

        native.diffuse_color = material.color
        native.use_nodes = True

        principled = native.node_tree.nodes.get("Principled BSDF")

        if principled is not None:
            principled.inputs["Base Color"].default_value = material.color
            principled.inputs["Metallic"].default_value = material.metallic
            principled.inputs["Roughness"].default_value = material.roughness

        return native

    def apply_material(self, obj, material):

        if obj is None or material is None:
            return obj

        native = self.create_material(material)

        if native is None:
            return obj

        obj.data.materials.clear()
        obj.data.materials.append(native)

        return obj

    # OBJECT CREATION

    def create_object(self, name, vertices, edges=None, faces=None):

        if self._context is None:
            raise RuntimeError("Drawing context has not been initialized.")

        mesh_data = bpy.data.meshes.new(name)

        mesh_data.from_pydata(
            vertices,
            edges or [],
            faces or []
        )

        mesh_data.update()

        obj = bpy.data.objects.new(name, mesh_data)

        self._context.collection.objects.link(obj)

        return obj

    # VERTEX

    def vertex(self, vertex):

        x, y, z = vertex.x, vertex.y, vertex.z

        radius = 1.0

        coordinates = [
            (x + radius, y, z),
            (x - radius, y, z),
            (x, y + radius, z),
            (x, y - radius, z),
            (x, y, z + radius),
            (x, y, z - radius)
        ]

        faces = [
            (0, 2, 4),
            (2, 1, 4),
            (1, 3, 4),
            (3, 0, 4),
            (2, 0, 5),
            (1, 2, 5),
            (3, 1, 5),
            (0, 3, 5)
        ]

        return self.create_object(
            "Vertex",
            coordinates,
            faces=faces
        )

    # EDGE

    def edge(self, edge):

        vertices = [
            edge.vertice_0,
            edge.vertice_1
        ]

        coordinates = [
            (vertex.x, vertex.y, vertex.z)
            for vertex in vertices
        ]

        return self.create_object(
            "Edge",
            coordinates,
            edges=[(0, 1)]
        )

    # EDGE LOOP

    def edge_loop(self, edge_loop):

        vertices = edge_loop._boundary_vertices()

        indices = {
            id(vertex): index
            for index, vertex in enumerate(vertices)
        }

        coordinates = [
            (vertex.x, vertex.y, vertex.z)
            for vertex in vertices
        ]

        edges = [
            (
                indices[id(edge._start)],
                indices[id(edge._end)]
            )
            for edge in edge_loop.boundary
        ]

        return self.create_object(
            "EdgeLoop",
            coordinates,
            edges=edges,
            faces=[tuple(range(len(vertices)))]
        )

    # FACE

    def face(self, face):
        return self.edge_loop(face.edge_loop)

    # MESH

    def mesh(self, mesh, obj=None):

        mesh._collect_topology()

        vertices = mesh.vertices
        edges = mesh.edges
        faces = mesh.faces

        indices = {
            id(vertex): index
            for index, vertex in enumerate(vertices)
        }

        coordinates = [
            (vertex.x, vertex.y, vertex.z)
            for vertex in vertices
        ]

        edge_indices = [
            (
                indices[id(edge.vertice_0)],
                indices[id(edge.vertice_1)]
            )
            for edge in edges
        ]

        face_indices = [
            tuple(
                indices[id(vertex)]
                for vertex in face.edge_loop._boundary_vertices()
            )
            for face in faces
        ]

        if obj is None:
            obj = self.create_object(
                mesh.name,
                coordinates,
                edges=edge_indices,
                faces=face_indices
            )

        else:
            mesh_data = obj.data

            mesh_data.clear_geometry()

            mesh_data.from_pydata(
                coordinates,
                edge_indices,
                face_indices
            )

            mesh_data.update()

        # CONNECT FRAMEWORK MESH TO BLENDER OBJECT

        mesh._blender_object = obj

        # Keep both Blender names synchronized.
        obj.name = mesh.name
        mesh._name = obj.name

        if obj.data is not None:
            obj.data.name = mesh.name

        # PER-FACE MATERIALS

        mesh_data = obj.data
        mesh_data.materials.clear()

        material_indices = {}

        def get_material_index(material):
            if material is None:
                return 0

            key = id(material)

            if key not in material_indices:
                native = self.create_material(material)

                material_indices[key] = len(mesh_data.materials)
                mesh_data.materials.append(native)

            return material_indices[key]

        get_material_index(mesh.material)

        for polygon, face in zip(mesh_data.polygons, faces):

            material = (
                face.material
                if face.material is not None
                else mesh.material
            )

            if material is not None:
                polygon.material_index = get_material_index(material)
            else:
                polygon.material_index = 0

        return obj

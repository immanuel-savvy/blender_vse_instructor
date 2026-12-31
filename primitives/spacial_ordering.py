class SpatialOrdering:

    @staticmethod
    def vertices(entity):
        vertices = {}
        visited = set()

        def traverse(obj):
            if obj is None or id(obj) in visited:
                return

            visited.add(id(obj))

            # Vertex collection
            if getattr(obj, "_is_vertex_array", False):
                for vertex in obj._vertices:
                    traverse(vertex)
                return

            # Individual vertex
            if hasattr(obj, "location"):
                vertices[id(obj)] = obj
                return

            # Individual edge
            if hasattr(obj, "_start") and hasattr(obj, "_end"):
                traverse(obj._start)
                traverse(obj._end)

            # Edge collection
            if hasattr(obj, "_edges"):
                for edge in obj._edges:
                    traverse(edge)

            # EdgeLoop: preserve topology during traversal.
            if hasattr(obj, "_boundary"):
                for edge in obj._boundary:
                    traverse(edge)

            # Face
            if hasattr(obj, "edge_loop"):
                traverse(obj.edge_loop)

            # Mesh or Face collection
            if hasattr(obj, "_faces"):
                for face in obj._faces:
                    traverse(face)

        traverse(entity)

        return list(vertices.values())

    @classmethod
    def position(cls, entity):
        vertices = cls.vertices(entity)

        if not vertices:
            return 0.0, 0.0, 0.0

        count = len(vertices)

        return tuple(
            sum(vertex.location[axis] for vertex in vertices) / count
            for axis in ("x", "y", "z")
        )

    @classmethod
    def sort(cls, entities):
        positioned = [
            (entity, cls.position(entity))
            for entity in entities
        ]

        positioned.sort(
            key=lambda item: (
                item[1][0],
                -item[1][1],
                -item[1][2]
            )
        )

        return [
            entity
            for entity, _ in positioned
        ]

    @classmethod
    def _boundary_vertices(cls, face):

        loop = getattr(face, "edge_loop", None)

        if loop is None:
            return cls.vertices(face)

        boundary = getattr(loop, "boundary", None)

        if boundary is None:
            return cls.vertices(face)

        # Use the actual topological boundary order.
        # Do not spatially sort these vertices.
        vertices = []

        for edge in boundary:
            vertex = edge._start

            if not any(vertex is item for item in vertices):
                vertices.append(vertex)

        return vertices

    @classmethod
    def face_normal(cls, face):

        vertices = cls._boundary_vertices(face)

        if len(vertices) < 3:
            return None

        normal_x = 0.0
        normal_y = 0.0
        normal_z = 0.0

        count = len(vertices)

        # Newell's method computes the normal of a polygon
        # using its ordered boundary vertices.
        for i in range(count):

            current = vertices[i]
            following = vertices[(i + 1) % count]

            normal_x += (
                (current.y - following.y)
                * (current.z + following.z)
            )

            normal_y += (
                (current.z - following.z)
                * (current.x + following.x)
            )

            normal_z += (
                (current.x - following.x)
                * (current.y + following.y)
            )

        magnitude = (
            normal_x ** 2
            + normal_y ** 2
            + normal_z ** 2
        ) ** 0.5

        if magnitude <= 1e-12:
            return None

        return (
            normal_x / magnitude,
            normal_y / magnitude,
            normal_z / magnitude
        )

    @classmethod
    def face_axis(cls, face, tolerance=1e-6):

        vertices = cls._boundary_vertices(face)

        if not vertices:
            return None

        normal = cls.face_normal(face)

        if normal is None:
            return None

        # Select the dominant normal axis.
        # Ties resolve in X, then Y, then Z order.
        axis = max(
            range(3),
            key=lambda index: abs(normal[index])
        )

        center = tuple(
            sum(
                (
                    vertex.x,
                    vertex.y,
                    vertex.z
                )[i]
                for vertex in vertices
            ) / len(vertices)
            for i in range(3)
        )

        return axis, center[axis]

    @classmethod
    def faces(cls, entities):

        def key(face):

            result = cls.face_axis(face)

            if result is None:

                position = cls.position(face)

                return (
                    3,
                    position[0],
                    -position[1],
                    -position[2]
                )

            axis, coordinate = result

            # X: negative to positive
            # Y: positive to negative
            # Z: negative to positive

            if axis == 0:
                direction = coordinate

            elif axis == 1:
                direction = -coordinate

            else:
                direction = coordinate

            return (
                axis,
                direction,
                0,
                0
            )

        return sorted(entities, key=key)

    @classmethod
    def refresh(cls, entity):

        visited = set()

        def traverse(obj):

            if obj is None or id(obj) in visited:
                return

            visited.add(id(obj))

            # Refresh vertex collection presentation.
            if getattr(obj, "_is_vertex_array", False):
                obj._vertices[:] = cls.sort(obj._vertices)

            # Refresh individual edge vertex presentation.
            elif (
                hasattr(obj, "_start")
                and hasattr(obj, "_end")
                and hasattr(obj, "_vertices")
            ):
                obj._vertices[:] = cls.sort(obj._vertices)

            # Refresh edge collection presentation.
            if hasattr(obj, "_edges"):
                obj._edges[:] = cls.sort(obj._edges)

            # Refresh face collection presentation.
            if hasattr(obj, "_faces"):
                obj._faces[:] = cls.faces(obj._faces)

            # Traverse actual topology without reordering it.
            if hasattr(obj, "_start") and hasattr(obj, "_end"):
                traverse(obj._start)
                traverse(obj._end)

            if hasattr(obj, "_edges"):
                for edge in obj._edges:
                    traverse(edge)

            if hasattr(obj, "_boundary"):
                for edge in obj._boundary:
                    traverse(edge)

            if hasattr(obj, "edge_loop"):
                traverse(obj.edge_loop)

            if hasattr(obj, "_faces"):
                for face in obj._faces:
                    traverse(face)

        traverse(entity)

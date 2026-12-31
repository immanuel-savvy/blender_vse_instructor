from bpy.props import BoolProperty, StringProperty
from bpy.types import AddonPreferences, PropertyGroup


class BlenderRemotePreferences(AddonPreferences):
    bl_idname = __package__.rsplit(".", 1)[0]

    active_page: StringProperty(default="PROFILE")
    profile_loaded: BoolProperty(default=False)
    profile_firstname: StringProperty(default="")
    profile_lastname: StringProperty(default="")
    profile_email: StringProperty(default="")
    profile_key: StringProperty(default="", options={"HIDDEN"})

    def draw(self, context):
        self.layout.label(text="Profile settings are managed in the Blender Remote sidebar.")


class ProfileCredentials(PropertyGroup):
    email: StringProperty(name="Email")
    password: StringProperty(name="Password", subtype="PASSWORD")
    profile_key: StringProperty(name="Profile Key", subtype="PASSWORD")

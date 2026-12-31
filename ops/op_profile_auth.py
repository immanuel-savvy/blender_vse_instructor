import bpy
from bpy.props import StringProperty

from ..core.profile_api import (
    ProfileApiError,
    get_profile,
    sign_in,
    validate_profile,
)


def _preferences(context):
    addon_id = __package__.rsplit(".", 1)[0]
    addon = context.preferences.addons.get(addon_id)
    if addon is None:
        raise ProfileApiError("Blender Remote preferences are unavailable")
    return addon.preferences


def _save_profile(preferences, profile, profile_key=""):
    preferences.profile_firstname = profile["firstname"].strip()
    preferences.profile_lastname = profile["lastname"].strip()
    preferences.profile_email = profile["email"].strip()
    preferences.profile_key = profile_key
    preferences.profile_loaded = True


class REMOTE_PROFILE_OT_sign_in(bpy.types.Operator):
    bl_idname = "remote_profile.sign_in"
    bl_label = "Sign In"
    bl_description = "Sign in with an email address and password"

    def execute(self, context):
        credentials = context.window_manager.remote_profile_credentials
        email = credentials.email.strip()
        if not email or not credentials.password:
            self.report({"ERROR"}, "Enter your email and password")
            return {"CANCELLED"}

        try:
            profile = validate_profile(sign_in(email, credentials.password))
            preferences = _preferences(context)
            _save_profile(preferences, profile)
        except ProfileApiError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        credentials.password = ""
        self.report({"INFO"}, "Signed in")
        return {"FINISHED"}


class REMOTE_PROFILE_OT_validate_key(bpy.types.Operator):
    bl_idname = "remote_profile.validate_key"
    bl_label = "Validate"
    bl_description = "Validate a profile key and load its profile"

    def execute(self, context):
        credentials = context.window_manager.remote_profile_credentials
        profile_key = credentials.profile_key.strip()
        if not profile_key:
            self.report({"ERROR"}, "Enter a profile key")
            return {"CANCELLED"}

        try:
            profile = validate_profile(get_profile(profile_key))
            preferences = _preferences(context)
            _save_profile(preferences, profile, profile_key=profile_key)
        except ProfileApiError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        credentials.profile_key = ""
        self.report({"INFO"}, "Profile key validated")
        return {"FINISHED"}


class REMOTE_PROFILE_OT_sign_out(bpy.types.Operator):
    bl_idname = "remote_profile.sign_out"
    bl_label = "Sign Out"
    bl_description = "Clear the saved profile and profile key"

    def execute(self, context):
        try:
            preferences = _preferences(context)
        except ProfileApiError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        preferences.profile_loaded = False
        preferences.profile_firstname = ""
        preferences.profile_lastname = ""
        preferences.profile_email = ""
        preferences.profile_key = ""
        credentials = context.window_manager.remote_profile_credentials
        credentials.email = ""
        credentials.password = ""
        credentials.profile_key = ""
        self.report({"INFO"}, "Signed out")
        return {"FINISHED"}


class REMOTE_UI_OT_select_page(bpy.types.Operator):
    bl_idname = "remote_ui.select_page"
    bl_label = "Open Page"
    bl_description = "Open a Blender Remote page"

    page_id: StringProperty()

    def execute(self, context):
        from ..ui.panel_profile import get_page

        page = get_page(self.page_id)
        if page is None:
            self.report({"ERROR"}, f"Unknown Blender Remote page: {self.page_id}")
            return {"CANCELLED"}

        try:
            _preferences(context).active_page = page.page_id
        except ProfileApiError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
        return {"FINISHED"}


classes = (
    REMOTE_PROFILE_OT_sign_in,
    REMOTE_PROFILE_OT_validate_key,
    REMOTE_PROFILE_OT_sign_out,
    REMOTE_UI_OT_select_page,
)

from bpy.types import Panel


class SidebarPage:
    def __init__(self, page_id, label, icon, draw):
        self.page_id = page_id
        self.label = label
        self.icon = icon
        self.draw = draw


_PAGES = []


def register_page(page):
    if get_page(page.page_id) is not None:
        raise ValueError(f"Duplicate Blender Remote page: {page.page_id}")
    _PAGES.append(page)


def get_page(page_id):
    return next((page for page in _PAGES if page.page_id == page_id), None)


def _preferences(context):
    addon_id = __package__.rsplit(".", 1)[0]
    addon = context.preferences.addons.get(addon_id)
    return addon.preferences if addon is not None else None


def _draw_profile(layout, context):
    preferences = _preferences(context)
    if preferences is None:
        layout.label(text="Blender Remote preferences are unavailable", icon="ERROR")
        return

    if preferences.profile_loaded:
        profile_box = layout.box()
        profile_box.label(text="Profile", icon="USER")
        profile_box.label(
            text=f"{preferences.profile_firstname} {preferences.profile_lastname}".strip()
        )
        profile_box.label(text=preferences.profile_email)
        profile_box.operator(
            "remote_profile.sign_out",
            text="Sign Out",
            icon="X",
        )
        return

    credentials = context.window_manager.remote_profile_credentials

    email_box = layout.box()
    email_box.label(text="Email Authentication", icon="USER")
    email_box.prop(credentials, "email")
    email_box.prop(credentials, "password")
    email_box.operator(
        "remote_profile.sign_in",
        text="Sign In",
        icon="CHECKMARK",
    )

    key_box = layout.box()
    key_box.label(text="Profile Key", icon="KEY_HLT")
    key_box.prop(credentials, "profile_key")
    key_box.operator(
        "remote_profile.validate_key",
        text="Validate",
        icon="CHECKMARK",
    )


register_page(SidebarPage("PROFILE", "Profile", "USER", _draw_profile))


def _draw_sidebar(layout, context):
    preferences = _preferences(context)
    if preferences is None:
        layout.label(text="Blender Remote preferences are unavailable", icon="ERROR")
        return
    if not _PAGES:
        layout.label(text="No pages are registered")
        return

    active_page = get_page(preferences.active_page)
    if active_page is None:
        active_page = _PAGES[0]
        preferences.active_page = active_page.page_id

    navigation = layout.grid_flow(
        row_major=True,
        columns=2,
        even_columns=True,
        even_rows=False,
        align=True,
    )
    for page in _PAGES:
        button = navigation.operator(
            "remote_ui.select_page",
            text=page.label,
            icon=page.icon,
            depress=page.page_id == active_page.page_id,
        )
        button.page_id = page.page_id

    layout.separator()
    active_page.draw(layout, context)


class VIEW3D_PT_blender_remote_pages(Panel):
    bl_label = "Blender Remote"
    bl_idname = "VIEW3D_PT_blender_remote_pages"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Remote"

    def draw(self, context):
        _draw_sidebar(self.layout, context)


class SEQUENCER_PT_blender_remote_pages(Panel):
    bl_label = "Blender Remote"
    bl_idname = "SEQUENCER_PT_blender_remote_pages"
    bl_space_type = "SEQUENCE_EDITOR"
    bl_region_type = "UI"
    bl_category = "Blender Remote"

    def draw(self, context):
        _draw_sidebar(self.layout, context)


classes = (
    VIEW3D_PT_blender_remote_pages,
    SEQUENCER_PT_blender_remote_pages,
)

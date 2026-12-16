import os

# Windows App Control on the Astra workstation blocks the Granian server DLL.
if os.name == "nt":
    os.environ.setdefault("REFLEX_USE_GRANIAN", "false")

import reflex as rx
from reflex.plugins.sitemap import SitemapPlugin

config = rx.Config(
    app_name="astra",
    plugins=[rx.plugins.RadixThemesPlugin(
        theme=rx.theme(appearance="light", accent_color="indigo", gray_color="slate", radius="medium"),
    )],
    disable_plugins=[SitemapPlugin],
    show_built_with_reflex=False,
)

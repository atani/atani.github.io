"""Hosts, store links and helpers shared by the free Peyo chart pages."""
import json

SITE = "https://atani.github.io"
PRODUCT_SITE = "https://atani.lolipop-now.app"
APP_STORE = {
    "en": "https://apps.apple.com/us/app/id6791587493",
    "ja": "https://apps.apple.com/jp/app/id6791587493",
}
PROVIDER_TOKEN = "129044417"


def app_store_link(locale, campaign):
    """App Store link with the provider token and a campaign token (ct)."""
    return f"{APP_STORE[locale]}?pt={PROVIDER_TOKEN}&ct={campaign}&mt=8"


def json_ld(data):
    """JSON for a <script type="application/ld+json"> block; `</` cannot close the script."""
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

"""Frontend resource lifecycle tests with HA API doubles."""

import asyncio
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "custom_components/heating_controller"
PATH = "/heating_controller/frontend/heating-controller-card.js"


class FakeResources:
    def __init__(self, items=(), *, fail_delete=False, fail_load=False):
        self.items = list(items)
        self.loaded = False
        self.deleted = []
        self.fail_delete = fail_delete
        self.fail_load = fail_load

    async def async_get_info(self):
        await asyncio.sleep(0)
        if self.fail_load:
            raise RuntimeError("read failed")
        self.loaded = True
        return {"resources": len(self.items)}

    def async_items(self):
        assert self.loaded
        return self.items.copy()

    async def async_delete_item(self, item_id):
        if self.fail_delete:
            raise RuntimeError("delete failed")
        self.deleted.append(item_id)
        self.items = [item for item in self.items if item["id"] != item_id]


def item(item_id, url, type_="module"):
    return {"id": item_id, "url": url, "type": type_}


class CardResourceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        def add(hass, url):
            hass.adds.append(url)

        def remove(hass, url):
            hass.removes.append(url)

        frontend = types.ModuleType("homeassistant.components.frontend")
        frontend.add_extra_js_url = add
        frontend.remove_extra_js_url = remove
        lovelace = types.ModuleType("homeassistant.components.lovelace")
        lovelace.LOVELACE_DATA = "lovelace"
        lovelace.MODE_STORAGE = "storage"
        with patch.dict(sys.modules, {
            "homeassistant.components.frontend": frontend,
            "homeassistant.components.lovelace": lovelace,
        }):
            spec = importlib.util.spec_from_file_location(
                "card_resources_test_adapter", ROOT / "card_resources.py"
            )
            cls.module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.module)

    def make(self, items=(), mode="storage", **kwargs):
        self.resources = FakeResources(items, **kwargs)
        self.hass = types.SimpleNamespace(
            adds=[], removes=[], data={
                "lovelace": types.SimpleNamespace(
                    resources=self.resources, resource_mode=mode
                )
            }
        )
        self.manager = self.module.CardResources(self.hass, "0.2.1")
        self.url = PATH + "?v=0.2.1"

    async def test_concurrent_helpers_register_once_and_last_unload_removes(self):
        self.make()
        await asyncio.gather(
            self.manager.async_acquire("one"),
            self.manager.async_acquire("two"),
        )
        await self.manager.async_acquire("one")
        self.assertEqual(self.hass.adds, [self.url])
        await self.manager.async_release("one")
        self.assertEqual(self.hass.removes, [])
        await self.manager.async_release("two")
        await self.manager.async_release("two")
        self.assertEqual(self.hass.removes, [self.url])
        await self.manager.async_acquire("three")
        self.assertEqual(self.hass.adds, [self.url, self.url])

    async def test_migrate_only_own_relative_module_resources(self):
        self.make([
            item("old", PATH + "?v=0.2.0"),
            item("no-query", PATH),
            item("current", self.module.CARD_RESOURCE_PATH + "?v=0.2.1"),
            item("other-card", "/local/other.js"),
            item("other-path", PATH + ".bak"),
            item("remote", "https://example.org" + PATH),
            item("not-module", PATH, "css"),
        ])
        await self.manager.async_acquire("one")
        self.assertEqual(self.hass.adds, [self.url])
        self.assertEqual(self.resources.deleted, ["old", "no-query", "current"])
        self.assertEqual(len(self.resources.items), 4)

    async def test_yaml_without_legacy_automatically_loads(self):
        self.make([item("other", "/local/other.js")], mode="yaml")
        await self.manager.async_acquire("one")
        self.assertEqual(self.hass.adds, [self.url])
        self.assertFalse(self.resources.deleted)

    async def test_yaml_legacy_is_not_modified_or_loaded_twice(self):
        self.make([item("old", PATH + "?v=0.2.0")], mode="yaml")
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_acquire("one")
        await self.manager.async_release("one")
        self.assertFalse(self.hass.adds)
        self.assertFalse(self.resources.deleted)
        self.assertFalse(self.hass.removes)

    async def test_failed_migration_preserves_existing_resource(self):
        self.make([item("old", PATH)], fail_delete=True)
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_acquire("one")
        self.assertEqual(self.hass.adds, [self.url])
        self.assertEqual(len(self.resources.items), 1)

    async def test_failed_resource_inspection_still_registers(self):
        self.make(fail_load=True)
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_acquire("one")
        self.assertEqual(self.hass.adds, [self.url])

    async def test_failed_registration_preserves_legacy_and_does_not_raise(self):
        self.make([item("old", PATH)])
        with patch.object(self.module, "add_extra_js_url", side_effect=RuntimeError("failed")):
            with self.assertLogs(self.module._LOGGER, "WARNING"):
                await self.manager.async_acquire("one")
        self.assertFalse(self.resources.deleted)
        await self.manager.async_release("one")
        self.assertFalse(self.hass.removes)

    async def test_version_parameter_uses_installed_manifest_version(self):
        self.make()
        later = self.module.CardResources(self.hass, "0.2.2")
        await later.async_acquire("one")
        self.assertEqual(self.hass.adds, [PATH + "?v=0.2.2"])


if __name__ == "__main__":
    unittest.main()

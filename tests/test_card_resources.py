"""Test resource persistence using HA's storage collection API contract."""

import asyncio
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "custom_components/heating_controller"
PATH = "/heating_controller/frontend/heating-controller-card.js"


def item(item_id, url, type_="module"):
    return {"id": item_id, "url": url, "type": type_}


class FakeResources:
    def __init__(self, items=(), *, fail_delete=False, fail_load=False, fail_write=False):
        self.items = [dict(i) for i in items]
        self.loaded = False
        self.created = []
        self.updated = []
        self.deleted = []
        self.fail_delete = fail_delete
        self.fail_load = fail_load
        self.fail_write = fail_write

    async def async_get_info(self):
        await asyncio.sleep(0)
        if self.fail_load:
            raise RuntimeError("read failed")
        self.loaded = True
        return {"resources": len(self.items)}

    def async_items(self):
        assert self.loaded
        return self.items.copy()

    async def async_create_item(self, data):
        assert self.loaded
        assert set(data) == {"url", "res_type"}
        if self.fail_write:
            raise RuntimeError("write failed")
        self.created.append(dict(data))
        new_item = item(f"created-{len(self.created)}", data["url"], data["res_type"])
        self.items.append(new_item)
        return new_item

    async def async_update_item(self, item_id, data):
        assert self.loaded
        assert set(data) == {"url", "res_type"}
        if self.fail_write:
            raise RuntimeError("write failed")
        self.updated.append((item_id, dict(data)))
        updated = item(item_id, data["url"], data["res_type"])
        self.items = [updated if i["id"] == item_id else i for i in self.items]
        return updated

    async def async_delete_item(self, item_id):
        assert self.loaded
        if self.fail_delete:
            raise RuntimeError("delete failed")
        self.deleted.append(item_id)
        self.items = [i for i in self.items if i["id"] != item_id]


class CardResourceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        lovelace = types.ModuleType("homeassistant.components.lovelace")
        lovelace.LOVELACE_DATA = "lovelace"
        lovelace.MODE_STORAGE = "storage"
        with patch.dict(sys.modules, {"homeassistant.components.lovelace": lovelace}):
            spec = importlib.util.spec_from_file_location(
                "card_resources_test_adapter", ROOT / "card_resources.py"
            )
            cls.module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.module)

    def make(self, items=(), mode="storage", **kwargs):
        self.resources = FakeResources(items, **kwargs)
        self.hass = types.SimpleNamespace(data={
            "lovelace": types.SimpleNamespace(
                resources=self.resources, resource_mode=mode
            )
        })
        self.manager = self.module.CardResources(self.hass, "0.2.3")
        self.url = PATH + "?v=0.2.3"

    async def test_repair_missing_resource_after_previous_version(self):
        self.make()
        await asyncio.gather(
            self.manager.async_ensure_registered(),
            self.manager.async_ensure_registered(),
        )
        self.assertEqual(self.resources.created, [{"url": self.url, "res_type": "module"}])
        self.assertEqual(self.resources.items, [item("created-1", self.url)])
        # Same installed version on a later HA restart is a no-op.
        await self.module.CardResources(self.hass, "0.2.3").async_ensure_registered()
        self.assertEqual(len(self.resources.created), 1)
        self.assertFalse(self.resources.updated)

    async def test_update_existing_id_on_upgrade(self):
        self.make([item("manual", PATH + "?v=0.2.0")])
        await self.manager.async_ensure_registered()
        self.assertEqual(self.resources.items, [item("manual", self.url)])
        self.assertFalse(self.resources.created)
        self.assertEqual(self.resources.updated, [
            ("manual", {"url": self.url, "res_type": "module"})])
        await self.module.CardResources(self.hass, "0.2.4").async_ensure_registered()
        self.assertEqual(self.resources.items, [item("manual", PATH + "?v=0.2.4")])

    async def test_keep_current_and_remove_only_exact_duplicates(self):
        others = [
            item("other-card", "/local/other.js"),
            item("other-path", PATH + ".bak"),
            item("remote", "https://example.org" + PATH),
            item("not-module", PATH, "css"),
        ]
        self.make([item("current", PATH + "?v=0.2.3"),
                   item("old", PATH + "?v=0.2.0"),
                   item("no-query", PATH), *others])
        await self.manager.async_ensure_registered()
        self.assertEqual(self.resources.items, [item("current", self.url), *others])
        self.assertEqual(self.resources.deleted, ["old", "no-query"])
        self.assertFalse(self.resources.updated)

    async def test_yaml_is_never_modified(self):
        for items in ([], [item("old", PATH + "?v=0.2.0")], [item("current", PATH + "?v=0.2.3")]):
            self.make(items, mode="yaml")
            if not items or items[0]["url"] != self.url:
                with self.assertLogs(self.module._LOGGER, "WARNING"):
                    await self.manager.async_ensure_registered()
            else:
                await self.manager.async_ensure_registered()
            self.assertEqual(self.resources.items, items)
            self.assertFalse(self.resources.created or self.resources.updated or self.resources.deleted)

    async def test_failed_update_preserves_existing_resources_and_retries(self):
        previous = [item("old", PATH), item("older", PATH + "?v=0.2.0")]
        self.make(previous, fail_write=True)
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_ensure_registered()
        self.assertEqual(self.resources.items, previous)
        self.assertFalse(self.resources.deleted)
        self.resources.fail_write = False
        await self.manager.async_ensure_registered()
        self.assertEqual(self.resources.items, [item("old", self.url)])

    async def test_failed_duplicate_cleanup_keeps_valid_resource(self):
        self.make([item("old", PATH), item("older", PATH + "?v=0.2.0")], fail_delete=True)
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_ensure_registered()
        self.assertIn(item("old", self.url), self.resources.items)
        self.assertEqual(len(self.resources.items), 2)

    async def test_failed_load_and_create_do_not_block_heating(self):
        self.make(fail_load=True)
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_ensure_registered()
        self.resources.fail_load = False
        self.resources.fail_write = True
        with self.assertLogs(self.module._LOGGER, "WARNING"):
            await self.manager.async_ensure_registered()
        self.resources.fail_write = False
        await self.manager.async_ensure_registered()
        self.assertEqual(self.resources.items, [item("created-1", self.url)])


if __name__ == "__main__":
    unittest.main()

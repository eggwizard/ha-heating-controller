"""Browser smoke tests for the optional card, using mocked HA state/services."""
import os
from pathlib import Path
import unittest

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT / "custom_components/heating_controller/frontend/heating-controller-card.js"
FIXTURE = """
const state=(entity_id,state,attributes={})=>({entity_id,state:String(state),attributes});
const climate="climate.virtual_bedroom";
const related={period:"number.renamed_period",on_minutes:"number.on",
  timer_minutes:"number.timer",timer:"switch.timer",phase:"sensor.phase",
  status:"sensor.status",phase_remaining:"sensor.phase_remaining",
  timer_remaining:"sensor.timer_remaining",timer_end:"sensor.timer_end",stop:"button.stop"};
const states={
  [climate]:state(climate,"heat",{friendly_name:"작은방1 난방",current_temperature:22,temperature:24,
    min_temp:5,max_temp:40,target_temp_step:1,preset_mode:"cyclic",controller_entities:related,source_hvac_mode:"off"}),
  "climate.other":state("climate.other","heat",{temperature:20}),
  [related.period]:state(related.period,60,{min:10,max:1440,step:1,unit_of_measurement:"min"}),
  [related.on_minutes]:state(related.on_minutes,10,{min:1,max:60,step:1,unit_of_measurement:"min"}),
  [related.timer_minutes]:state(related.timer_minutes,2,{min:0.5,max:24,step:0.5,unit_of_measurement:"h"}),
  [related.timer]:state(related.timer,"on"),
  [related.phase]:state(related.phase,"resting"),
  [related.status]:state(related.status,"matched"),
  [related.phase_remaining]:state(related.phase_remaining,40,{unit_of_measurement:"min"}),
  [related.timer_remaining]:state(related.timer_remaining,100,{unit_of_measurement:"min"}),
  [related.timer_end]:state(related.timer_end,"2026-12-22T13:00:00+00:00"),
  [related.stop]:state(related.stop,"unknown"),
};
window.calls=[];
window.hass={states,locale:{language:"ko"},config:{time_zone:"Asia/Seoul",unit_system:{temperature:"°C"}},
  callService:async(domain,service,data)=>{calls.push({domain,service,data});if(window.rejectRequest)throw new Error("mock failure");}};
window.card=document.createElement("heating-controller-card");
card.setConfig({entity:climate});card.hass=hass;document.body.append(card);
"""
class CardBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
    def setUp(self):
        self.page = self.browser.new_page(viewport={"width":390,"height":900})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.set_content("<style>body{margin:8px;font:16px system-ui;color:#222} heating-controller-card{display:block;max-width:450px} </style>")
        self.page.add_script_tag(path=str(CARD), type="module")
        self.page.wait_for_function("() => !!customElements.get('heating-controller-card')")
        self.page.evaluate("() => {" + FIXTURE + "}")
        self.card = self.page.locator("heating-controller-card")
    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.page.close()
    def click(self, key):
        self.card.locator("#"+key).click()
    def last(self):
        return self.page.evaluate("calls.at(-1)")
    def test_mobile_layout_and_state(self):
        self.assertEqual(self.card.locator("#phase").inner_text(),"휴지 중")
        self.assertEqual(self.card.locator("#target").inner_text(),"24°C")
        self.assertEqual(self.card.locator("#timer").inner_text(),"ON")
        self.assertIn("오후",self.card.locator("#end").inner_text())
        self.assertEqual(self.card.locator("#current").inner_text(),"22°C")
        for width in (320,390,720):
            self.page.set_viewport_size({"width":width,"height":900})
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.page.evaluate("hass.locale.language='en';card.hass=hass;document.body.style.cssText='margin:8px;background:#171717;--primary-text-color:#eee;--secondary-text-color:#bbb;--card-background-color:#222;--secondary-background-color:#333;'")
        self.assertEqual(self.card.locator("#phase").inner_text(),"Resting")
        if os.environ.get("CARD_SCREENSHOT"):
            self.page.set_viewport_size({"width":390,"height":900})
            self.page.screenshot(path=os.environ["CARD_SCREENSHOT"])
    def test_controls_no_optimistic_state(self):
        self.click("power")
        self.assertEqual(self.last(),{"domain":"climate","service":"set_hvac_mode","data":{"entity_id":"climate.virtual_bedroom","hvac_mode":"off"}})
        self.assertEqual(self.card.locator("#power").get_attribute("aria-pressed"),"true")
        self.click("plus")
        self.assertEqual(self.last()["data"]["temperature"],25)
        self.click("normal")
        self.assertEqual(self.last()["data"]["preset_mode"],"normal")
        self.click("timer")
        self.assertEqual(self.last()["service"],"turn_off")
        field=self.card.locator("#period")
        field.fill("90")
        field.press("Tab")
        self.assertEqual(self.last(),{"domain":"number","service":"set_value","data":{"entity_id":"number.renamed_period","value":90}})
        count=self.page.evaluate("calls.length")
        field.fill("5");field.press("Tab")
        self.assertEqual(self.page.evaluate("calls.length"),count)
        self.assertTrue(self.card.locator("#notice").is_visible())
    def test_offline_stop_preview_and_foreign_source(self):
        self.page.evaluate("hass.states['climate.virtual_bedroom'].state='unavailable';card.hass=hass")
        self.click("power")
        self.assertEqual(self.last(),{"domain":"button","service":"press","data":{"entity_id":"button.stop"}})
        self.assertTrue(self.card.locator("#plus").is_disabled())
        self.page.evaluate("card.preview=true;card.hass=hass")
        self.assertTrue(self.card.locator("#power").is_disabled())
        self.assertTrue(self.card.locator("#timer").is_disabled())
        self.page.evaluate("card.preview=false;card.setConfig({entity:'climate.other'})")
        self.assertTrue(self.card.locator("#power").is_disabled())
        self.assertTrue(self.card.locator("#timer").is_disabled())
    def test_error_and_editor(self):
        self.page.evaluate("window.rejectRequest=true")
        self.click("plus")
        self.assertIn("mock failure",self.card.locator("#notice").inner_text())
        self.page.evaluate("window.editor=card.constructor.getConfigElement();editor.setConfig({entity:'climate.virtual_bedroom'});editor.hass=hass;document.body.append(editor);editor.addEventListener('config-changed',e=>window.changed=e.detail.config)")
        editor=self.page.locator("heating-controller-card-editor")
        self.assertEqual(editor.locator("option").count(),2)
        editor.locator("select").select_option("")
        self.assertEqual(self.page.evaluate("changed.entity"),"")
if __name__ == "__main__":
    unittest.main(verbosity=2)

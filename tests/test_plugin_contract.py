import json
import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "manifest.json").read_text())

    def test_manifest_exposes_single_bar_widget(self):
        self.assertEqual(self.manifest["schemaVersion"], 1)
        self.assertEqual(self.manifest["id"], "azdo.sprint-tasks")
        self.assertEqual(self.manifest["kinds"], ["bar-widget"])
        self.assertEqual(self.manifest["entryPoints"]["barWidget"], "Panel.qml")
        self.assertFalse(self.manifest["barWidget"]["allowMultiple"])

    def test_manifest_does_not_publish_an_azure_context(self):
        defaults = self.manifest["barWidget"]["defaults"]
        self.assertEqual(defaults["organization"], "")
        self.assertEqual(defaults["project"], "")
        self.assertEqual(defaults["team"], "")
        self.assertEqual(defaults["assignedTo"], "")
        schema = {item["key"]: item for item in self.manifest["barWidget"]["schema"]}
        for key in ("organization", "project", "team", "assignedTo"):
            self.assertEqual(schema[key]["defaultValue"], "")


class PanelContractTests(unittest.TestCase):
    def setUp(self):
        self.panel = (ROOT / "Panel.qml").read_text()

    def test_panel_has_native_popup_and_keyboard_contract(self):
        for component in ("Panel {", "WidgetButton {", "KeyboardPanel {", "PanelKeyCatcher {", "ListView {"):
            self.assertIn(component, self.panel)
        self.assertIn("onActivateRequested: root.openSelectedTask()", self.panel)
        self.assertIn("onCloseRequested: root.close()", self.panel)
        self.assertIn("function status(): string", self.panel)

    def test_panel_launches_urls_without_shell_interpolation(self):
        self.assertIn('Quickshell.execDetached(["omarchy-launch-browser", String(task.url)])', self.panel)
        self.assertNotIn('["bash", "-c"', self.panel)

    def test_remote_task_text_is_plain_text(self):
        self.assertGreaterEqual(self.panel.count("textFormat: Text.PlainText"), 4)
        self.assertIn("title: Model.plainLabel(root.sprintName)", self.panel)

    def test_refresh_result_is_bound_to_its_starting_context(self):
        self.assertIn("property string processContext", self.panel)
        self.assertIn("root.processContext !== root.contextKey", self.panel)
        self.assertIn("onContextKeyChanged:", self.panel)
        self.assertIn('sprintName = "Current sprint"', self.panel)

    def test_panel_gets_helper_from_plugin_metadata(self):
        self.assertIn("bar.barWidgetRegistry.metadataFor(moduleName)", self.panel)
        self.assertIn('pluginSourceDir + "/azdo_tasks.py"', self.panel)


if __name__ == "__main__":
    unittest.main()

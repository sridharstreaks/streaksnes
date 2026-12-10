"""Static checks of the Studio scripts against the served markup."""

import re
import unittest

from forge.resources import ROOT

HTML = (ROOT / 'web' / 'index.html').read_text(encoding='utf-8')
SCRIPTS = ('studio.js', 'workbenches.js', 'chr-png.js')
REFERENCE = re.compile(r"\$\('([A-Za-z0-9-]+)'\)|(?:click|onFile|benchFile|benchTask)\('([A-Za-z0-9-]+)'")


class WebUiTest(unittest.TestCase):
    def test_scripts_only_reference_declared_elements(self):
        declared = set(re.findall(r'id="([^"]+)"', HTML)) | set(re.findall(r"id='([^']+)'", HTML))
        self.assertIn('project-workspace', declared)
        for name in SCRIPTS:
            text = (ROOT / 'web' / name).read_text(encoding='utf-8')
            for match in REFERENCE.finditer(text):
                target = match.group(1) or match.group(2)
                self.assertIn(target, declared, f'{name} references #{target}, which index.html does not declare.')

    def test_every_script_is_served_and_loaded(self):
        served = (ROOT / 'forge' / 'server.py').read_text(encoding='utf-8')
        for name in SCRIPTS:
            self.assertIn(f"'/{name}'", served)
            self.assertIn(f'src="/{name}"', HTML)

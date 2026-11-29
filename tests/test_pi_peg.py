import unittest

from archive_pi_peg import separate_generation, tool_shape


class DiagnosticTests(unittest.TestCase):
    def test_preserve_generated_whitespace(self):
        prefix = '<|im_start|>assistant\n'
        raw = ' \n[]\n'
        log = 'full peg-native output triggering error:\n=== BEGIN ===\n'+prefix+raw+'\n=== END ===\n'
        self.assertEqual(separate_generation(log,prefix),raw)
        with self.assertRaises(ValueError):
            separate_generation(log,'different prefix')
        with self.assertRaises(ValueError):
            separate_generation(log+log,prefix)

    def test_name_and_envelope_are_independent(self):
        tools = [{'function':{'name':'bash'}}]
        for raw, published, envelope in (
            ('[{"name":"ls","dir":"inbox"}]',False,False),
            ('[{"name":"ls","arguments":{"command":"ls inbox"}}]',False,True),
            ('[{"name":"bash","command":"ls inbox"}]',True,False),
            ('[{"name":"bash","arguments":{"command":"ls inbox"}}]',True,True)
        ):
            with self.subTest(raw=raw):
                entry = tool_shape(raw,tools)['entries'][0]
                self.assertEqual((entry['published'],entry['argument_object']),(published,envelope))

    def test_empty_array_is_valid_json_without_an_action(self):
        self.assertEqual(tool_shape('[]',[]),dict(valid_json=True,array=True,count=0,entries=[]))
        self.assertFalse(tool_shape('[',[])['valid_json'])


if __name__=='__main__':
    unittest.main()

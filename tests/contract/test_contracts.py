import json, unittest, hashlib, re
from pathlib import Path
from jsonschema import Draft202012Validator as V, FormatChecker
from referencing import Registry, Resource

F = Path('fixtures')
schemas = {p.name.split('-')[0].split('.')[0]: json.loads(p.read_bytes())
           for p in Path('contracts/v0.1').glob('*.json')}
registry = Registry().with_resources((s['$id'], Resource.from_contents(s)) for s in schemas.values())
validators = {k: V(s, registry=registry, format_checker=FormatChecker()) for k,s in schemas.items()}

class Contracts(unittest.TestCase):
    def test_schema(self):
        for s in schemas.values():
            V.check_schema(s)
            for ref in re.findall(r'"\$ref": "([^"]+)"', json.dumps(s)):
                registry.resolver(s['$id']).lookup(ref)

    def test_examples(self):
        for k,v in validators.items():
            if k == "worker":
                rows = json.loads((F/"job.json").read_bytes())
                for row in rows:
                    v.validate(row)
                rows[0]["input_refs"][0]["kind"] = "asset_spec"
                self.assertFalse(v.is_valid(rows[0]))
                continue
            rows = json.loads((F/(k+'.json')).read_bytes())
            self.assertEqual(len(rows),len(schemas[k]['oneOf']))
            for i,row in enumerate(rows):
                for e in v.iter_errors(row):
                    print(k,i,[(x.json_path,x.message[:60]) for x in e.context if x.schema_path[0]==i])
                    self.failures = True
                self.assertFalse(v.is_valid(dict(row,actor_id='human')))
        for p in (F/'structure').glob('*'):
            validators['domain'].validate(json.loads(p.read_bytes()))
        self.assertFalse(getattr(self,'failures',False))

    def test_invalid(self):
        for name,path,value in json.loads((F/'invalid.json').read_bytes()):
            row = json.loads((F/(name+'.json')).read_bytes())
            node = row
            keys = path.split('.')
            for key in keys[:-1]:
                node = node[int(key) if key.isdigit() else key]
            node[keys[-1]] = value
            if isinstance(row,list):
                row = row[int(keys[0])]
            with self.subTest(path=path):
                self.assertFalse(validators.get(name,validators['domain']).is_valid(row))

    def test_chain(self):
        root = F/'semantic-chain'
        data = (root/'style.json').read_bytes()
        style = json.loads(data)
        scene = json.loads((root/'scene.json').read_bytes())
        for row in (style,scene):
            validators['domain'].validate(row)
        ref = {k:style[k] for k in ('kind','entity_id','revision_id')}
        ref['content_sha256'] = hashlib.sha256(data).hexdigest()
        self.assertEqual(scene['input_refs'],[ref])
        self.assertEqual(scene['payload']['style'],ref)
        self.assertEqual(scene['project_id'],style['project_id'])
        image = scene['payload']['image']
        blob = (root/image['relative_path']).read_bytes()
        self.assertEqual((len(blob),hashlib.sha256(blob).hexdigest()),(image['bytes'],image['sha256']))

    def test_states(self):
        doc = next(Path('docs/architecture').glob('GAME*')).read_text()
        edges = re.findall(r'^    (\w+) --> (\w+):',doc,re.M)
        states = schemas['domain']['$defs']['BuildJob']['properties']['status']['enum']
        self.assertEqual(set(states),set(sum(edges,())))
        self.assertEqual(set(states)-{a for a,b in edges},{'succeeded','failed','cancelled','superseded'})
        self.assertEqual(len(edges),24)

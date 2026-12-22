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
        self.assertEqual(set(states)-{a for a,b in edges},{'succeeded','failed','cancelled','superseded','budget_breach'})
        self.assertEqual(len(edges),26)

    def test_review(self):
        record = next(r for r in json.loads((F/'domain.json').read_bytes())
                      if 'decision' in r.get('payload', {}))
        payload = record['payload']
        previous = payload['supersedes']
        for actor, decision, codes, valid in json.loads((F/'review.json').read_bytes()):
            with self.subTest(actor=actor, decision=decision, codes=codes):
                payload.update(actor=actor, decision=decision,
                               waived_advisory_codes=codes, supersedes=None)
                self.assertEqual(validators['domain'].is_valid(record), valid)
        payload.update(actor='automation', decision='reject',
                       waived_advisory_codes=[], supersedes=previous)
        self.assertFalse(validators['domain'].is_valid(record))
        cmd = next(c for c in json.loads((F/'api.json').read_bytes())
                   if c['command'] == 'submit_review')
        for key in ('actor', 'actor_id', 'actor_type'):
            self.assertFalse(validators['api'].is_valid(
                dict(cmd, payload=dict(cmd['payload'], **{key:'human'}))))

    def test_scenario_inputs(self):
        # Check counterexample premises only. No simulated HTTP or scheduler.
        import graphlib
        cases = json.loads((F/'scenarios.json').read_bytes())
        trace = json.loads((F/'trace.json').read_bytes())
        self.assertEqual(set(trace), set(cases) | {'review'})
        for item in trace.values():
            self.assertTrue(callable(getattr(self, item['test'])))
            self.assertEqual(item['runtime'], 'not-run')
        def cyclic(c):
            graph = graphlib.TopologicalSorter()
            for a,b in c['edges']:
                graph.add(a,b)
            try:
                graph.prepare()
            except graphlib.CycleError:
                return True
            return False

        def tampered(c):
            root = F/'semantic-chain'
            sha = json.loads((root/'scene.json').read_bytes())['input_refs'][0]['content_sha256']
            return (c['mutation'] == 'append LF to style.json' and
                    hashlib.sha256((root/'style.json').read_bytes()+b'\n').hexdigest() != sha)

        checks = {
            'deny_artifact': (403, lambda c: c['resource_project'] not in c['principal_projects']),
            'stale_edit': (409, lambda c: c['expected'] < c['head']),
            'unsafe_cloud': ('not_ready', lambda c: c['mode']=='cloud' and not (c['tls'] and c['auth'])),
            'late_result': ('quarantine', lambda c: c['returned'] < c['active_fence']),
            'bbox': ('reject', lambda c: any(a+b>1 for a,b in zip(c['xywh'],c['xywh'][2:]))),
            'duplicates': ('reject each', lambda c: all(len(set(c[k])) < len(c[k])
                                                       for k in ('asset','instance','material'))),
            'unknown_material': ('reject', lambda c: c['use'] not in c['catalog']),
            'missing': ('reject', lambda c: set(c['refs'])-set(c['exists'])),
            'cross_project': ('reject', lambda c: c['source'] != c['target']),
            'cycle': ('reject', cyclic),
            'digest': ('reject', tampered),
            'old_review': ('block', lambda c: c['approved'] != c['target']),
            'qa': ('block', lambda c: c['blocking_fail']>0),
            'rights': ('block', lambda c: c['rights']=='review_required'),
            'publish': (403, lambda c: c['role']=='worker'),
            'duplicate_version': (409, lambda c: c['existing']==c['proposed'] and c['different_digest']),
            'manual': ('branch only', lambda c: c['head'].startswith('manual_') and c['head']!=c['job_base']),
            'paid': ('unknown_outcome', lambda c: c['receipt'] is None and c['timeout'])
        }
        self.assertEqual(set(cases),set(checks))
        for name,(expected,check) in checks.items():
            with self.subTest(case=name):
                self.assertTrue(check(cases[name]))
                self.assertEqual(cases[name]['expect'],expected)

    def test_web(self):
        web = validators['web']
        web.validate({'method':'GET','project_id':'prj_A'})
        for row in json.loads((F/'web.json').read_bytes()):
            self.assertFalse(validators['api'].is_valid(row))
            if row['method'] in ('DELETE','PATCH'):
                del row['expected_row_version']
                self.assertFalse(web.is_valid(row))
        self.assertFalse(web.is_valid({'method':'GET','limit':101}))
        self.assertFalse(web.is_valid({'method':'GET','project_id':'prj_A','cursor':'x'}))

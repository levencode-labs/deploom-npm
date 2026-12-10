import copy, importlib.util, json, pathlib, tempfile, unittest
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('collect',HERE/'collect.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
cohort=json.loads((HERE/'cohort-v1.json').read_text());matrix=json.loads((HERE/'matrix-v1.json').read_text())
class Receipts(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
  self.cell=next(x for x in matrix['rows'] if x['id']=='E01-linux');self.case=next(x for x in cohort['cases'] if x['id']=='E01');self.project=cohort['projects'][self.case['project']]
  self.log=self.root/'step.log';self.log.write_text('explicit fixture log\n')
  item={'path':'step.log','bytes':self.log.stat().st_size,'sha256':m.sha(self.log)}
  phase={'status':'PASS','phase':'baseline','commands':[{'exitCode':0,'log':item} for _ in range(len(self.case['checks'])+1)],'lockSha256':'a'*64,'lockAfterChecksSha256':'a'*64}
  self.report={'runnerSha256':m.sha(HERE/'replay.py'),'toolsLockSha256':m.sha(HERE/'tools/package-lock.json'),'caseId':'E01','sourceCommit':self.project['commit'],'cohortSha256':m.sha(HERE/'cohort-v1.json'),'matrixSha256':m.sha(HERE/'matrix-v1.json'),'node':'v24.22.3','managerVersion':'1.22.22','platform':'Linux','architecture':'x86_64','files':[item],'status':'NO_CHANGE','phases':[phase,copy.deepcopy(phase)],'negativeControls':[{'kind':'wrong-lock-digest','status':'PASS'}]}
 def tearDown(self):self.tmp.cleanup()
 def check(self):return m.validate(self.report,self.root,self.case,self.project,self.cell)
 def test_valid(self):self.assertEqual(self.check(),'NO_CHANGE')
 def test_tamper(self):
  self.log.write_text('altered');self.assertRaisesRegex(ValueError,'CONTENT_MISMATCH',self.check)
 def test_changed_source(self):
  self.report['sourceCommit']='0'*40;self.assertRaisesRegex(ValueError,'SOURCE_IDENTITY',self.check)
 def test_faked_platform(self):
  self.report['platform']='Darwin';self.assertRaisesRegex(ValueError,'NATIVE_PLATFORM',self.check)
 def test_forged_pass_from_failure(self):
  self.report['phases'][1]['commands'][1]['exitCode']=2;self.assertRaisesRegex(ValueError,'PROMOTED_FAILED',self.check)
 def test_missing_original_check(self):
  self.report['phases'][1]['commands']=[];self.assertRaisesRegex(ValueError,'MISSING_DECLARED_CHECK',self.check)
 def test_unbound_command_log(self):
  self.report['files']=[];self.assertRaisesRegex(ValueError,'UNBOUND_COMMAND_LOG',self.check)
 def test_wrong_parser_toolchain(self):
  self.report['node']='v24.18.0';self.assertRaisesRegex(ValueError,'TOOLCHAIN',self.check)
 def test_missing_negative(self):
  self.report['negativeControls']=[];self.assertRaisesRegex(ValueError,'NEGATIVE_CONTROL',self.check)
 def test_plan_retains_all_five_directions(self):
  self.assertEqual(len(cohort['cases']),10)
  directions={x['direction'] for x in cohort['cases']};self.assertEqual(len(directions),5)
  for direction in directions:self.assertEqual(sum(x['direction']==direction for x in cohort['cases']),2)
  self.assertGreaterEqual(len({x['project'] for x in cohort['cases']}),5)
if __name__=='__main__':unittest.main()

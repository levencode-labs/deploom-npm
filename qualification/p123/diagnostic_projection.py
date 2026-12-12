"""Cross-repository projection test. Set PYTHONPATH to the pinned MCP src and tests."""
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import socket
import subprocess
import sys
from contextlib import closing
from unittest.mock import patch

from deploom_mcp import server, installed_diagnostics as diag, refresh_history, public_cache, shared_records_v2 as v2
import test_source_diagnostics as fixtures
import test_public_cache as osv
import test_knowledge_freshness as life


async def check(case):
    signed = fixtures.SourceDistinctionTests()
    advisory = osv.PublicCacheTests()
    try:
        signed.setUp()
        advisory.setUp()
        folder = advisory.root / 'osv'
        public_cache.refresh(folder, advisory.fetch)
        env = {'DEPLOOM_MCP_OSV_DIR':str(folder), 'DEPLOOM_MCP_RECORDS_DIR':str(signed.root)}
        q = dict(life.QUERY)
        if case == 'expired':
            signed.clock.return_value += life.life.AGE
        elif case == 'miss':
            q.update(from_version='10.0.0', to_version='10.0.1')
        elif case == 'outside':
            q.update(package='@private/private-query-canary')
            env['DEPLOOM_MCP_PRIVATE_SCOPES'] = '@private'
        elif case == 'partial':
            rows = {name: {'status':'READY'} for name in refresh_history.SOURCES}
            rows['osv'] = {'status':'UNKNOWN','reason':'SNAPSHOT_UNAVAILABLE',
                           'observations':{'failure':{'httpStatus':618,'category':'UNCLASSIFIED',
                           'mechanism':'UNCLASSIFIED','private':'private-query-canary'}}}
            assert refresh_history.record(folder, {'sources':rows}, signed.root)
        elif case != 'healthy':
            with closing(sqlite3.connect(signed.root/v2.DB)) as db, db:
                db.execute({'missing':'DELETE FROM edition', 'invalid':'UPDATE edition SET sig=zeroblob(64)',
                            'corrupt':'UPDATE shard SET data=zeroblob(2)'}[case])
        def snapshot():
            return {f:f.read_bytes() for root in (signed.root,folder) for f in root.rglob('*') if f.is_file()}
        before = snapshot()
        # Windows ProactorEventLoop uses isinstance(sock, socket.socket) on its own pipe.
        with patch.dict(os.environ,env,clear=True), patch.object(socket.socket, '__init__', side_effect=AssertionError('network')):
            response = await server.get_installed_state_tool(**q)
            wire = response.model_dump(by_alias=True)
            report = wire['structuredContent']
            assert wire['isError'] == (not report['ok'])
            assert json.loads(response.content[0].text) == report
            assert snapshot() == before
            human = diag.human_readable(report)
            assert report['knowledgeQuery']['diagnosis']['code'] in human
            assert all(r['diagnosis']['explanation'] in human for r in report['sources'].values())
        result = subprocess.run(['node',str(Path(__file__).with_suffix('.cjs')),*sys.argv[1:]],
            input=json.dumps(report),text=True,stdout=subprocess.PIPE,check=True,timeout=15)
        k = report['sources']['knowledgeV2']
        obs = report['sources']['osv']['lastRefresh'].get('observations',{}).get('failure')
        if case == 'partial':
            assert obs['httpStatus']==618 and obs['mechanism']=='UNCLASSIFIED'
        code = k['diagnosis']['code']
        query = report['knowledgeQuery']['diagnosis']['code']
        assert query != 'VERIFIED_NO_MATCH' or case=='miss'
        expected = {'healthy':'MATCH_FOUND', 'miss':'VERIFIED_NO_MATCH', 'outside':'UNSUPPORTED_SCOPE'}
        if case in expected:
            assert query == expected[case], (case, query)
        return dict(case=case, source=code, query=query, axes=k['dimensions'], failure=obs, **json.loads(result.stdout))
    finally:
        advisory.doCleanups()
        signed.doCleanups()


async def main():
    if not __debug__ or len(sys.argv)!=3:
        raise ValueError('Use normal Python and pass npm source and Playground source paths')
    cases = [await check(c) for c in ('healthy','miss','outside','expired','corrupt','missing','invalid','partial')]
    print(json.dumps({'scope':'MCP_TOOL_SOURCE_AND_DISPLAY_PROJECTIONS_TEST_KEY_NOT_RELEASE',
          'status':'PASS','cases':cases},indent=2))


if __name__=='__main__':
    asyncio.run(main())

import hashlib,json,sqlite3,sys,time
from pathlib import Path
sys.path[:0]=[str(Path('build/consumer-modern/src').resolve()),str(Path('cache').resolve())]
from deploom_mcp import shared_records_v2,shared_records_v3
from evidence_scopes import annotate_corpus
root=Path('build/audit-live-knowledge-cache')
source=Path('knowledge/v2/records.json').read_bytes()
scoped=annotate_corpus(source,Path('knowledge/v3/evidence-scopes.json').read_bytes(),trusted_commit='1f334a35df6c8a18990de57da0b5b9eb205ebf4c')
result={'scope':'SOURCE_READER_LIVE_READBACK','installedRelease':False,'readerCommit':'12a0cb448c61a4c8dac3c2598b602d2c428aa2f8','observedAtEpoch':int(time.time()),'editions':[]}
for reader,expected in [(shared_records_v2,source),(shared_records_v3,scoped)]:
    row={'schema':reader.SCHEMA}
    try:
        row['refreshed']=reader.refresh(root)
        if row['refreshed']:
            with sqlite3.connect(root/reader.DB) as db:
                raw,sig=db.execute('SELECT raw,sig FROM edition WHERE id=1').fetchone()
                index=reader.verified_index(raw,sig)
                freshness=reader.read_freshness(db,index,raw)
                found={}
                for bucket,descs in index['buckets'].items():
                    for desc in descs:
                        payload=db.execute('SELECT data FROM shard WHERE path=?',(desc['path'],)).fetchone()[0]
                        for record in reader.verified_shard(payload,desc,bucket):
                            assert record['id'] not in found
                            found[record['id']]=record
                assert found=={r['id']:r for r in json.loads(expected)['records']}
                row.update({'signatureVerified':True,'freshness':freshness,'revision':index['revision'],'records':index['recordCount'],'indexSha256':hashlib.sha256(raw).hexdigest(),'sourceSha256':index['sourceSha256'],'exactCorpusParity':True})
    except BaseException as e:
        row['errorType']=type(e).__name__
    result['editions'].append(row)
    Path('build/audit-live-knowledge.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(row),flush=True)
assert all(e.get('exactCorpusParity') and e['freshness']['freshness']=='FRESH' for e in result['editions'])

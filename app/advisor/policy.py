"""Versioned lexical retrieval from the checked-in policy source, with line citations."""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from app.text import msg, term

POLICY_PATH = Path(__file__).resolve().parents[2] / 'docs' / 'standards' / 'QUY_DINH_CAB_1703_VTNET.md'


def tokens(text):
    text = unicodedata.normalize('NFD', str(text).lower()).replace(term('advisor.policy.dd_char'), 'd')
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    return re.findall(r'[a-z0-9]{2,}', text)


def retrieve_policy(snapshot, fields, path=POLICY_PATH):
    if not path.is_file():
        return {'status': 'NOT_EVALUABLE', 'reasons': [msg('advisor.policy.doc_not_found_reason')], 'clauses': []}
    raw = path.read_bytes()
    lines = raw.decode('utf-8').splitlines()
    digest = hashlib.sha256(raw).hexdigest()
    # Every passage retains its exact source location. No generated clauses.
    chunks=[]; heading=''; start=1; buffer=[]
    for number,line in enumerate(lines,1):
        if line.startswith('#') or len('\n'.join(buffer)) > 1200:
            if buffer and any(s.strip() for s in buffer):
                chunks.append({'start':start,'end':number-1,'heading':heading,'text':'\n'.join(buffer)})
            buffer=[];start=number
        if line.startswith('#'):
            heading=line.lstrip('# ').strip()
        buffer.append(line)
    if buffer:chunks.append({'start':start,'end':len(lines),'heading':heading,'text':'\n'.join(buffer)})
    confirmed_domain=fields.get('domain',{})
    domain=confirmed_domain.get('value') if confirmed_domain.get('state') in ('CONFIRMED','EXTRACTED') and confirmed_domain.get('evidence_refs') else None
    query=' '.join([str(snapshot.cr.get('title','')),str(snapshot.cr.get('description','')),str(domain or '')])
    query_terms=set(tokens(query));counts=[Counter(tokens(c['heading']+' '+c['text'])) for c in chunks]
    df=Counter(term for count in counts for term in count)
    ranked=[]
    for chunk,count in zip(chunks,counts):
        length=sum(count.values()) or 1
        score=sum(math.log(1+(len(chunks)-df[t]+.5)/(df[t]+.5))*count[t]/(count[t]+1.2*(.25+.75*length/100)) for t in query_terms if count[t])
        # The core safeguards are explicitly common to all CRs in the source.
        common=term('advisor.policy.core_safeguards_heading') in chunk['heading']
        if score or common:
            ranked.append((score+ (100 if common else 0),chunk))
    ranked.sort(key=lambda x:x[0],reverse=True)
    clauses=[{**chunk,'source':path.name,'source_hash':digest,
              'evidence_ref':f'{path.name}:L{chunk["start"]}-L{chunk["end"]}',
              'applicability':'COMMON' if term('advisor.policy.core_safeguards_heading') in chunk['heading'] else 'CANDIDATE'} for _,chunk in ranked[:6]]
    return {'status':'PARTIAL' if clauses else 'NOT_EVALUABLE', 'source':path.name,
            'source_hash':digest,'retrieval_method':'BM25_LEXICAL', 'confirmed_domain':domain,
            'clauses':clauses,'reasons':[msg('advisor.policy.candidate_basis_reason')],
            'coverage':msg('advisor.policy.coverage_note')}

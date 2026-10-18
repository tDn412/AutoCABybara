"""Contextual review findings; never changes command execution permissions."""
import re
from collections import Counter

from app.compat.bo_parser import classify

NOTES = {'ACTION_RULE_INFERRED', 'LLM_STEP_ANNOTATION'}
SAVE_CONFIG = re.compile(r'copy (?:running-config|run) (?:startup-config|start)|write(?: memory| mem)?|wr(?: mem)?|save(?: force)?|'
                         r'save (?:sys )?config|admin save|execute backup config \S+.*')
NO_ROLLBACK = re.compile(r'(?:không|ko) (?:có|cần) rollback|no rollback|^(?:n/?a|none|không)$')
CONTEXT_ONLY = re.compile(r'config (?:global|vdom)|configure terminal|conf t|exit|return|end|edit \S+|next|terminal length 0')


def _is_real_write(command):
    """A command that changes configuration, not a read, a context switch or a save."""
    return classify(command) == 'WRITE' and not CONTEXT_ONLY.fullmatch(command) and not SAVE_CONFIG.fullmatch(command)


RANK = {'CRITICAL':0,'HIGH':1,'ERROR':1,'MEDIUM':2,'WARNING':3,'WARN':3,'LOW':4,'INFO':5}


def contextualize(findings, scripts):
    steps = {s['uid']:s for script in scripts for s in script.get('steps',[])}
    previous = {}
    for script in scripts:
        by_node = {}
        for step in script.get('steps',[]):
            key = (step.get('node'),step.get('phase'))
            previous[step['uid']] = by_node.get(key,[])[-12:]
            by_node.setdefault(key,[]).append(step.get('command','').strip().lower())
    for finding in findings:
        step = steps.get(finding.step_uid,{})
        command = ' '.join(step.get('command','').lower().split())
        if finding.code == 'INCOMPLETE_STEP' and step.get('phase') == 'rollback' and NO_ROLLBACK.search(command):
            # the author wrote that this row has no rollback: a statement, not an empty cell
            finding.severity = 'INFO'
            finding.title = 'Ghi rõ không có rollback cho bước này'
            finding.detail = f'Ô rollback ghi "{step.get("command","").strip()}"; xác nhận bước tương ứng không làm thay đổi trạng thái.'
            continue
        if finding.code != 'WRITE_IN_CHECK':continue
        if SAVE_CONFIG.fullmatch(command) and not any(_is_real_write(c) for c in previous.get(finding.step_uid,[])):
            # saving the running config to startup (backup before/after the change) does not alter what runs;
            # it stays blocked from the check simulator, it just is not a review blocker.
            # After a real write in the same check block, saving persists that write: it stays HIGH.
            finding.severity = 'INFO'
            finding.title = 'Lưu cấu hình trong bước kiểm tra'
            finding.detail += ' · Lưu running-config ra startup (sao lưu) là thao tác chuẩn trước/sau tác động; không làm đổi cấu hình đang chạy.'
            continue
        if re.fullmatch(r'(?:config (?:global|vdom)|configure terminal|conf t|exit|return|end)',command):
            # FortiOS end can commit changes: retain HIGH when writes precede it.
            writes = any(re.match(r'^(set|unset|edit|delete|append|purge)\b',c) for c in previous.get(finding.step_uid,[]))
            if command == 'end' and writes:
                finding.detail += ' · Có thao tác cấu hình trước end; cần kiểm tra khả năng áp dụng cấu hình theo vendor.'
            else:
                finding.severity='WARNING'
                finding.title='Lệnh chuyển ngữ cảnh trong bước kiểm tra'
                finding.detail += ' · Chưa đủ bằng chứng vendor/ngữ cảnh để kết luận ghi cấu hình; vẫn không cho phép chạy trong bộ kiểm tra.'
    return findings


def review_groups(findings):
    groups={}
    for f in sorted(findings,key=lambda f:RANK.get(f.severity,5)):
        if f.code in NOTES:continue
        # Preserve distinct source content while combining repeated target instances.
        key=(f.code,f.severity,f.title,f.detail)
        g=groups.setdefault(key,{'code':f.code,'severity':f.severity,'title':f.title,'detail':f.detail,
                                'count':0,'finding_ids':[],'evidence_refs':[],'step_uids':[]})
        g['count']+=1;g['finding_ids'].append(f.id)
        g['evidence_refs']=list(dict.fromkeys(g['evidence_refs']+f.evidence_refs))
        if f.step_uid:g['step_uids'].append(f.step_uid)
    return list(groups.values())


def summary_sources(findings, stages, clauses):
    ranked=sorted(findings,key=lambda f:RANK.get(f.severity,5))
    selected=[];seen=set()
    for f in ranked:
        if f.code in NOTES or f.code in seen:continue
        seen.add(f.code);selected.append({'source_ref':f.id,'text':f.title+' '+f.detail})
        if len(selected)==6:break
    for stage in stages:
        if stage.status in {'PARTIAL','NOT_EVALUABLE','FAILED'}:
            selected.append({'source_ref':'stage:'+stage.stage,'text':stage.stage+': '+ '; '.join(stage.reasons)})
    selected.extend({'source_ref':c['evidence_ref'],'text':c['text']} for c in clauses[:3])
    return selected


def coverage_by_phase(scripts, annotations):
    covered={a.source_ref for a in annotations}
    counts={}
    for script in scripts:
        for s in script.get('steps',[]):
            g=counts.setdefault(s.get('phase','unknown'),{'total':0,'annotated':0})
            g['total']+=1;g['annotated']+=int(s['uid'] in covered)
    return counts

-- Additive, isolated synthetic review ledger. No clinical release or prescription.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
-- Definer functions have only the same case metadata scope plus bounded cleanup authority.
create policy review_assigned_owner on care_private.cases for select to ezcare_care_owner using(care_private.kind()='doctor' and doctor_id=care_private.actor() and state='assigned' and consent and care_private.eligible(doctor_id,doctor_revision,verification_revision));
create policy review_case_lock on care_private.cases for update to ezcare_care_owner using(care_private.actor() in(patient_id,creator,doctor_id)) with check(false);
alter policy case_source_metadata on memory_private.profiles to ezcare_care_runtime,ezcare_care_owner;
set local role ezcare_care_owner;
create function care_private.review_access(cid uuid, ar int, doctor_only boolean default false) returns boolean language sql stable set search_path=pg_catalog as $$
 select exists(select 1 from care_private.cases c join memory_private.profiles p on p.id=c.source_profile
 where c.id=cid and c.revision=ar and c.state='assigned' and c.consent and c.access_expires>clock_timestamp() and c.patient_expires>clock_timestamp()
 and care_private.eligible(c.doctor_id,c.doctor_revision,c.verification_revision) and p.consent and p.revision=c.source_revision and p.consent_epoch=c.source_epoch
 and ((care_private.kind()='doctor' and c.doctor_id=care_private.actor()) or (not doctor_only and care_private.kind()='patient' and c.patient_id=care_private.actor())));
$$;
create function care_private.review_cleanup(cid uuid) returns boolean language sql stable set search_path=pg_catalog as $$ select exists(select 1 from care_private.cases where id=cid and care_private.actor() in(patient_id,creator)) $$;
create table care_private.review_heads(
 case_id uuid not null references care_private.cases on delete cascade, assignment_revision int not null,
 sequence int not null default 0, content_revision int not null default 1, context_revision int not null default 0,
 review_state text not null default 'pending' check(review_state in ('pending','modified','simulated_approved','rejected','needs_information','emergency_interrupted','invalidated')),
 consultation text not null default 'none' check(consultation in ('none','requested','accepted','active','completed')),
 emergency boolean not null default false, approval jsonb, primary key(case_id,assignment_revision)
);
create table care_private.review_revisions(
 case_id uuid not null, assignment_revision int not null, revision int not null check(revision between 1 and 8),
 id uuid not null unique, content_sha256 text not null, content jsonb not null, canonical_content text not null,
 parent_sha256 text, created_by uuid not null, created_at timestamptz not null default clock_timestamp(),
 primary key(case_id,assignment_revision,revision), foreign key(case_id,assignment_revision) references care_private.review_heads on delete cascade
);
create table care_private.review_events(
 case_id uuid not null, assignment_revision int not null, sequence int not null,
 operation_id uuid not null, actor uuid not null, role text not null, action text not null,
 revision_id uuid, content_sha256 text, details jsonb not null default '{}', recorded_at timestamptz not null default clock_timestamp(),
 primary key(case_id,assignment_revision,sequence), unique(case_id,assignment_revision,operation_id),
 foreign key(case_id,assignment_revision) references care_private.review_heads on delete cascade
);
create table care_private.case_messages(
 case_id uuid not null, assignment_revision int not null, id uuid primary key default gen_random_uuid(),
 sequence int not null, actor uuid not null, role text not null, kind text not null check(kind in ('info_request','info_response','consultation')),
 code text not null, text text not null, reply_to uuid references care_private.case_messages on delete cascade,
 recorded_at timestamptz not null default clock_timestamp(),
 foreign key(case_id,assignment_revision) references care_private.review_heads on delete cascade
);
alter table care_private.review_heads enable row level security; alter table care_private.review_heads force row level security;
alter table care_private.review_revisions enable row level security; alter table care_private.review_revisions force row level security;
alter table care_private.review_events enable row level security; alter table care_private.review_events force row level security;
alter table care_private.case_messages enable row level security; alter table care_private.case_messages force row level security;
create policy review_head_owner on care_private.review_heads to ezcare_care_owner using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id)) with check(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id));
create policy review_revision_owner on care_private.review_revisions to ezcare_care_owner using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id)) with check(care_private.review_access(case_id,assignment_revision));
create policy review_event_owner on care_private.review_events to ezcare_care_owner using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id)) with check(care_private.review_access(case_id,assignment_revision) or (care_private.review_cleanup(case_id) and action='access_invalidated'));
create policy message_owner on care_private.case_messages to ezcare_care_owner using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id)) with check(care_private.review_access(case_id,assignment_revision));
create policy head_doctor on care_private.review_heads for select to ezcare_care_runtime using(care_private.review_access(case_id,assignment_revision,true));
create policy revision_doctor on care_private.review_revisions for select to ezcare_care_runtime using(care_private.review_access(case_id,assignment_revision,true));
create policy events_doctor on care_private.review_events for select to ezcare_care_runtime using(care_private.review_access(case_id,assignment_revision,true));
create policy messages_participants on care_private.case_messages for select to ezcare_care_runtime using(care_private.review_access(case_id,assignment_revision));
create function care_private.immutable_review() returns trigger language plpgsql set search_path=pg_catalog as $$ begin raise insufficient_privilege; end $$;
create trigger immutable_review_revision before update on care_private.review_revisions for each row execute function care_private.immutable_review();
create trigger immutable_review_event before update on care_private.review_events for each row execute function care_private.immutable_review();
create trigger immutable_case_message before update on care_private.case_messages for each row execute function care_private.immutable_review();

create function care_private.review_text(category text, code text) returns text language sql immutable set search_path=pg_catalog as $$ select case category||':'||code when 'question:duration' then 'SYNTHETIC clarification: how long has the fictional blue marker been present?' when 'question:onset' then 'SYNTHETIC clarification: when did the fictional marker first appear?' when 'question:allergies' then 'SYNTHETIC clarification: is the made-up allergy record unchanged?' when 'answer:two_days' then 'SYNTHETIC patient report: the fictional marker has been present for two days.' when 'answer:three_days' then 'SYNTHETIC patient report: the fictional marker has been present for three days.' when 'answer:yesterday' then 'SYNTHETIC patient report: the fictional marker began yesterday.' when 'answer:unchanged' then 'SYNTHETIC patient report: the made-up allergy record is unchanged.' when 'answer:unknown' then 'SYNTHETIC patient report: this information is unknown.' when 'chat:doctor_hello' then 'SYNTHETIC doctor: welcome to this fictional case consultation. No real clinical advice is provided.' when 'chat:doctor_marker_question' then 'SYNTHETIC doctor: please confirm whether the imaginary marker is unchanged.' when 'chat:doctor_ack' then 'SYNTHETIC doctor: your fictional message was received for review; this is not a clinical conclusion.' when 'chat:patient_hello' then 'SYNTHETIC patient: I accept this fictional consultation and understand that no real care is provided.' when 'chat:patient_no_change' then 'SYNTHETIC patient: the imaginary marker is unchanged in this fixture.' when 'chat:patient_changed' then 'SYNTHETIC patient: the imaginary marker changed in this fixture; this is an unverified report.' when 'note:fixture_reviewed' then 'FICTIONAL doctor modification: selected source-bound fixture considerations retained for simulated review only.' when 'note:needs_reconciliation' then 'FICTIONAL doctor modification: differences between source wording and patient reports require reconciliation; no fact is clinically verified.' end $$;
create function care_private.review_content_valid(v jsonb) returns boolean language sql immutable set search_path=pg_catalog as $$
 select (select count(*) from jsonb_object_keys(v))=3 and v ?& array['source_draft','selection','modification_label']
 and (select count(*) from jsonb_object_keys(v->'selection'))=4 and v->'selection' ?& array['differentials','include_investigation','include_mock_treatment','note']
 and jsonb_array_length(v->'selection'->'differentials') between 1 and 2
 and not exists(select 1 from jsonb_array_elements_text(v->'selection'->'differentials') x where x not in ('pattern_alpha','pattern_beta'))
 and jsonb_typeof(v->'selection'->'include_investigation')='boolean' and jsonb_typeof(v->'selection'->'include_mock_treatment')='boolean'
 and v->>'modification_label'=care_private.review_text('note',v->'selection'->>'note');
$$;

create function care_private.review_dispatch(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare b jsonb:=p->'body'; op text:=p->>'action'; cid uuid:=(b->>'case_id')::uuid; ar int:=(b->>'assignment_revision')::int;
 a uuid:=care_private.actor(); k text:=care_private.kind(); h care_private.review_heads; c care_private.cases; r care_private.review_revisions;
 base jsonb; canonical text; act text:=b->>'action'; nextseq int; mid uuid; request_code text; remaining boolean; result jsonb;
begin
 if a is null or not care_private.review_access(cid,ar) then raise insufficient_privilege; end if;
 -- Serialize review writes with assignment/withdrawal changes; no doctor assignment-edit grant.
 perform pg_advisory_xact_lock(hashtextextended(cid::text,442));
 select * into c from care_private.cases where id=cid for update;
 if c.revision<>ar then raise serialization_failure; end if;
 select * into h from care_private.review_heads where case_id=cid and assignment_revision=ar for update;
 if op='init' and not found then
  if k<>'doctor' then raise insufficient_privilege; end if;
  select content into base from care_private.payloads where case_id=cid;
  if base is null or b->'content'->'source_draft'<>base then raise check_violation; end if;
  canonical:=b->>'canonical_content';
  if not care_private.review_content_valid(b->'content') or canonical::jsonb is distinct from b->'content' or encode(sha256(convert_to(canonical,'UTF8')),'hex')<>b->>'content_sha256' then raise check_violation; end if;
  insert into care_private.review_heads(case_id,assignment_revision) values(cid,ar) returning * into h;
  insert into care_private.review_revisions(case_id,assignment_revision,revision,id,content_sha256,content,canonical_content,created_by) values(cid,ar,1,(b->>'revision_id')::uuid,b->>'content_sha256',b->'content',canonical,a);
 end if;
 if h.case_id is null then
  if op='state' then return jsonb_build_object('sequence',0,'review_state','pending','consultation','none','emergency',false,'context_revision',0,'messages','[]'::jsonb,'release_enabled',false,'fictional',true); end if;
  raise check_violation;
 end if;
 select * into r from care_private.review_revisions where case_id=cid and assignment_revision=ar and revision=h.content_revision;
 if op='emergency' and h.emergency then op:='state'; end if;
 if op not in ('state','init') then
  if h.sequence>=64 and op<>'emergency' then raise check_violation; end if;
  if op<>'emergency' and ((b->>'expected_sequence')::int<>h.sequence or h.emergency) then raise serialization_failure; end if;
  if h.review_state='rejected' and op<>'emergency' then raise check_violation; end if;
  nextseq:=h.sequence+1;
  if (op='message' or (op='doctor' and act='request_information') or (op='patient' and act='answer_information')) and (select count(*) from care_private.case_messages where case_id=cid and assignment_revision=ar)>=40 then raise check_violation; end if;
  if op='invalidate_approval' then h.approval:=null;h.review_state:='pending';act:='approval_authorization_invalidated';
  elsif op='doctor' then
   if k<>'doctor' or (b->>'revision_id')::uuid<>r.id or b->>'content_sha256'<>r.content_sha256 or b->>'context_reviewed'<>'true' then raise serialization_failure; end if;
   if h.review_state='rejected' then raise check_violation; end if;
   if act='approve' then
    if h.review_state not in ('pending','modified') or h.consultation not in ('none','completed') or exists(select 1 from care_private.case_messages q where q.case_id=cid and q.assignment_revision=ar and q.kind='info_request' and not exists(select 1 from care_private.case_messages s where s.reply_to=q.id and s.code<>'unknown')) then raise check_violation; end if;
    h.review_state:='simulated_approved';
    h.approval:=jsonb_build_object('contract','ezcare.approval-target.0.4.2.1','fictional',true,'case_id',cid,'patient_id',c.patient_id,'patient_profile',c.patient_profile,'doctor_id',a,'doctor_session',care_private.ctx()->>'session','doctor_revision',c.doctor_revision,'verification_revision',c.verification_revision,'assignment_revision',ar,'consent_revision',c.consent_revision,'review_revision_id',r.id,'review_revision',r.revision,'content_sha256',r.content_sha256,'source_target',c.target,'context_revision',h.context_revision,'review_sequence',nextseq,'approved_at',clock_timestamp(),'release_enabled',false,'prescription_enabled',false);
   elsif act='modify' then
    if h.content_revision>=8 or h.review_state not in ('pending','modified','simulated_approved') then raise check_violation; end if;
    canonical:=b->>'canonical_content';
    if not care_private.review_content_valid(b->'content') or canonical::jsonb is distinct from b->'content' or encode(sha256(convert_to(canonical,'UTF8')),'hex')<>b->>'new_content_sha256' or b->'content'->'source_draft'<>r.content->'source_draft' or b->>'new_content_sha256'=r.content_sha256 then raise check_violation; end if;
    h.content_revision:=h.content_revision+1;
    insert into care_private.review_revisions(case_id,assignment_revision,revision,id,content_sha256,content,canonical_content,parent_sha256,created_by) values(cid,ar,h.content_revision,(b->>'new_revision_id')::uuid,b->>'new_content_sha256',b->'content',canonical,r.content_sha256,a);
    h.review_state:='modified';h.approval:=null;
   elsif act='reject' then h.review_state:='rejected';h.approval:=null;
   elsif act='request_information' then
    if b->>'safe_text' is distinct from care_private.review_text('question',b->>'question') or b->>'question' not in ('duration','onset','allergies') then raise check_violation; end if;
    if (select count(*) from care_private.case_messages where case_id=cid and assignment_revision=ar and kind='info_request')>=10 then raise check_violation; end if;
    insert into care_private.case_messages(case_id,assignment_revision,sequence,actor,role,kind,code,text) values(cid,ar,nextseq,a,k,'info_request',b->>'question',b->>'safe_text');
    h.review_state:='needs_information';h.approval:=null;h.context_revision:=h.context_revision+1;
   elsif act='request_consultation' and h.consultation='none' then h.consultation:='requested';h.approval:=null;h.review_state:='pending';h.context_revision:=h.context_revision+1;
   elsif act='start_consultation' and h.consultation='accepted' then h.consultation:='active';h.approval:=null;h.review_state:='pending';h.context_revision:=h.context_revision+1;
   elsif act='complete_consultation' and h.consultation='active' then h.consultation:='completed';h.approval:=null;h.review_state:='pending';h.context_revision:=h.context_revision+1;
   else raise check_violation;
   end if;
  elsif op='patient' then
   if k<>'patient' then raise insufficient_privilege; end if;
   if act='accept_consultation' and h.consultation='requested' then h.consultation:='accepted';
   elsif act='answer_information' then
    if b->>'safe_text' is distinct from care_private.review_text('answer',b->>'answer') then raise check_violation; end if;
    select code into request_code from care_private.case_messages where id=(b->>'request_id')::uuid and case_id=cid and assignment_revision=ar and kind='info_request';
    if request_code is null or exists(select 1 from care_private.case_messages where reply_to=(b->>'request_id')::uuid) then raise check_violation; end if;
    if not ((request_code='duration' and b->>'answer' in ('two_days','three_days','unknown')) or (request_code='onset' and b->>'answer' in ('yesterday','unknown')) or (request_code='allergies' and b->>'answer' in ('unchanged','unknown'))) then raise check_violation; end if;
    insert into care_private.case_messages(case_id,assignment_revision,sequence,actor,role,kind,code,text,reply_to) values(cid,ar,nextseq,a,k,'info_response',b->>'answer',b->>'safe_text',(b->>'request_id')::uuid);
   else raise check_violation; end if;
   h.review_state:='pending';h.approval:=null;h.context_revision:=h.context_revision+1;
  elsif op='message' then
   if b->>'safe_text' is distinct from care_private.review_text('chat',b->>'code') then raise check_violation; end if;
   if h.consultation<>'active' or h.review_state='rejected' or (k='doctor' and b->>'code' not in ('doctor_hello','doctor_marker_question','doctor_ack')) or (k='patient' and b->>'code' not in ('patient_hello','patient_no_change','patient_changed')) then raise check_violation; end if;
   if (select count(*) from care_private.case_messages where case_id=cid and assignment_revision=ar)>=40 then raise check_violation; end if;
   insert into care_private.case_messages(case_id,assignment_revision,sequence,actor,role,kind,code,text) values(cid,ar,nextseq,a,k,'consultation',b->>'code',b->>'safe_text');
   h.approval:=null;h.review_state:='pending';h.context_revision:=h.context_revision+1;
  elsif op='emergency' then h.emergency:=true;h.approval:=null;h.review_state:='emergency_interrupted';h.context_revision:=h.context_revision+1;act:='emergency';
  else raise insufficient_privilege; end if;
  update care_private.review_heads set sequence=nextseq,content_revision=h.content_revision,context_revision=h.context_revision,review_state=h.review_state,consultation=h.consultation,emergency=h.emergency,approval=h.approval where case_id=cid and assignment_revision=ar returning * into h;
  insert into care_private.review_events(case_id,assignment_revision,sequence,operation_id,actor,role,action,revision_id,content_sha256,details) values(cid,ar,nextseq,(b->>'operation_id')::uuid,a,k,coalesce(act,op),r.id,r.content_sha256,case when h.approval is not null then h.approval else '{}'::jsonb end);
 end if;
 result:=jsonb_build_object('sequence',h.sequence,'review_state',h.review_state,'consultation',h.consultation,'emergency',h.emergency,'context_revision',h.context_revision,'fictional',true,'release_enabled',false,'messages',coalesce((select jsonb_agg(to_jsonb(m)-'case_id'-'assignment_revision') from (select * from care_private.case_messages where case_id=cid and assignment_revision=ar order by sequence) m),'[]'::jsonb));
 if k='doctor' then
  select * into r from care_private.review_revisions where case_id=cid and assignment_revision=ar and revision=h.content_revision;
  result:=result||jsonb_build_object('current_revision',to_jsonb(r)-'canonical_content','approval',h.approval,'revision_history',coalesce((select jsonb_agg(jsonb_build_object('revision',x.revision,'id',x.id,'content_sha256',x.content_sha256,'parent_sha256',x.parent_sha256,'created_at',x.created_at)) from care_private.review_revisions x where x.case_id=cid and x.assignment_revision=ar),'[]'::jsonb),'audit',coalesce((select jsonb_agg(to_jsonb(e)) from care_private.review_events e where e.case_id=cid and e.assignment_revision=ar),'[]'::jsonb));
 end if;
 return result;
end $$;
-- Cancellation/reassignment purges clinical revisions/transcripts but retains nonclinical audit bindings.
create or replace function care_private.purge(cid uuid) returns void language plpgsql security definer set search_path=pg_catalog as $$ declare old_head care_private.review_heads; begin
 if not care_private.review_cleanup(cid) then raise insufficient_privilege; end if;
 delete from care_private.payloads where case_id=cid;
 delete from care_private.case_messages where case_id=cid;
 delete from care_private.review_revisions where case_id=cid;
 for old_head in select * from care_private.review_heads where case_id=cid and review_state<>'invalidated' for update loop
  insert into care_private.review_events(case_id,assignment_revision,sequence,operation_id,actor,role,action) values(cid,old_head.assignment_revision,old_head.sequence+1,gen_random_uuid(),care_private.actor(),care_private.kind(),'access_invalidated');
  update care_private.review_heads set approval=null,review_state='invalidated',sequence=sequence+1 where case_id=cid and assignment_revision=old_head.assignment_revision;
 end loop;
end $$;
create function care_private.block_emergency_reassignment() returns trigger language plpgsql security definer set search_path=pg_catalog as $$ begin
 if new.state='assigned' and new.revision<>old.revision and exists(select 1 from care_private.review_heads where case_id=old.id and emergency) then raise check_violation; end if;
 return new;
end $$;
create trigger block_emergency_reassignment before update on care_private.cases for each row execute function care_private.block_emergency_reassignment();

grant execute on function care_private.review_access(uuid,int,boolean),care_private.review_cleanup(uuid),care_private.review_dispatch(jsonb) to ezcare_care_runtime;
grant select on care_private.review_heads,care_private.review_revisions,care_private.review_events,care_private.case_messages to ezcare_care_runtime;
reset role;

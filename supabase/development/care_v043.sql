-- Additive fictional artifact lifecycle. Never actual medical issuance or execution.
do $$ begin
 if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if;
end $$;
set local role ezcare_care_owner;

create table care_private.delivery_heads (
 id uuid primary key, case_id uuid not null, assignment_revision int not null,
 approval_sequence int not null, approval jsonb not null, approval_sha256 text not null,
 artifact_sha256 text not null, revision int not null default 1,
 state text not null default 'prepared' check(state in ('prepared','released','acknowledged','invalidated')),
 created_at timestamptz not null default clock_timestamp(), released_at timestamptz, acknowledged_at timestamptz,
 unique(case_id,assignment_revision,approval_sequence),
 foreign key(case_id,assignment_revision) references care_private.review_heads on delete cascade
);
create table care_private.delivery_bodies (
 id uuid primary key references care_private.delivery_heads on delete cascade,
 case_id uuid not null, assignment_revision int not null, content jsonb not null, canonical_content text not null
);
create table care_private.delivery_events (
 id uuid not null references care_private.delivery_heads on delete cascade,
 case_id uuid not null, assignment_revision int not null, revision int not null,
 operation_id uuid not null, actor uuid not null, role text not null,
 action text not null check(action in ('prepared','released','acknowledged','invalidated')),
 request_sha256 text not null, artifact_sha256 text not null,
 recorded_at timestamptz not null default clock_timestamp(),
 primary key(id,revision), unique(case_id,assignment_revision,operation_id)
);
alter table care_private.delivery_heads enable row level security;
alter table care_private.delivery_heads force row level security;
alter table care_private.delivery_bodies enable row level security;
alter table care_private.delivery_bodies force row level security;
alter table care_private.delivery_events enable row level security;
alter table care_private.delivery_events force row level security;
create policy delivery_head_owner on care_private.delivery_heads to ezcare_care_owner
 using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id))
 with check(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id));
create policy delivery_body_owner on care_private.delivery_bodies to ezcare_care_owner
 using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id))
 with check(care_private.review_access(case_id,assignment_revision));
create policy delivery_event_owner on care_private.delivery_events to ezcare_care_owner
 using(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id))
 with check(care_private.review_access(case_id,assignment_revision) or care_private.review_cleanup(case_id));
create policy delivery_heads_doctor on care_private.delivery_heads for select to ezcare_care_runtime
 using(care_private.review_access(case_id,assignment_revision,true));
create policy delivery_events_doctor on care_private.delivery_events for select to ezcare_care_runtime
 using(care_private.review_access(case_id,assignment_revision,true));

create function care_private.delivery_access(did uuid) returns boolean language sql stable security definer
 set search_path=pg_catalog as $$
 select exists(select 1 from care_private.delivery_heads d join care_private.review_heads h
 on h.case_id=d.case_id and h.assignment_revision=d.assignment_revision
 where d.id=did and care_private.review_access(d.case_id,d.assignment_revision)
 and d.state in ('prepared','released','acknowledged') and not h.emergency
 and h.review_state='simulated_approved' and h.approval=d.approval and h.sequence=d.approval_sequence
 and (care_private.kind()='doctor' or d.state in ('released','acknowledged')));
$$;
create policy delivery_safe_body on care_private.delivery_bodies for select to ezcare_care_runtime
 using(care_private.delivery_access(id));
create trigger immutable_delivery_body before update on care_private.delivery_bodies
 for each row execute function care_private.immutable_review();
create trigger immutable_delivery_event before update on care_private.delivery_events
 for each row execute function care_private.immutable_review();

-- Clinical review changes invalidate artifacts transactionally and erase their bodies.
create function care_private.invalidate_delivery() returns trigger language plpgsql security definer
 set search_path=pg_catalog as $$ declare d care_private.delivery_heads; begin
 for d in select * from care_private.delivery_heads where case_id=new.case_id
 and assignment_revision=new.assignment_revision and state<>'invalidated' for update loop
  if new.emergency or new.review_state<>'simulated_approved'
  or new.approval is distinct from d.approval or new.sequence<>d.approval_sequence then
   update care_private.delivery_heads set state='invalidated',revision=revision+1 where id=d.id;
   delete from care_private.delivery_bodies where id=d.id;
   insert into care_private.delivery_events(id,case_id,assignment_revision,revision,operation_id,actor,role,action,request_sha256,artifact_sha256)
   values(d.id,d.case_id,d.assignment_revision,d.revision+1,gen_random_uuid(),care_private.actor(),care_private.kind(),'invalidated','',d.artifact_sha256);
  end if;
 end loop;
 return new;
end $$;
create trigger invalidate_delivery_after_review after update on care_private.review_heads
 for each row execute function care_private.invalidate_delivery();

create function care_private.delivery_dispatch(p jsonb) returns jsonb language plpgsql security definer
 set search_path=pg_catalog as $$
declare
 b jsonb:=p->'body'; op text:=p->>'action'; cid uuid:=(b->>'case_id')::uuid;
 ar int:=(b->>'assignment_revision')::int; a uuid:=care_private.actor(); k text:=care_private.kind();
 h care_private.review_heads; c care_private.cases; d care_private.delivery_heads;
 prior care_private.delivery_events; r care_private.review_revisions;
 v jsonb; raw text; expected jsonb; result jsonb; event_name text; stamp bigint;
begin
 if a is null or not care_private.review_access(cid,ar) then raise insufficient_privilege; end if;
 perform pg_advisory_xact_lock(hashtextextended(cid::text,442));
 select * into c from care_private.cases where id=cid for update;
 if op='interrupt' then
  if c.revision is distinct from ar then raise serialization_failure; end if;
  insert into care_private.review_heads(case_id,assignment_revision) values(cid,ar) on conflict do nothing;
  perform care_private.review_dispatch(jsonb_build_object('action','emergency','body',b));
  return jsonb_build_object('emergency',true);
 end if;
 select * into h from care_private.review_heads where case_id=cid and assignment_revision=ar for update;
 if h.case_id is null and op='state' and (b->>'expected_review_sequence')::int=0 then return jsonb_build_object('status','not_released','revision',0); end if;
 if c.revision is distinct from ar or h.sequence is distinct from (b->>'expected_review_sequence')::int then raise serialization_failure; end if;
 if op not in ('state','prepare','release','acknowledge') then raise insufficient_privilege; end if;
 if op<>'state' then
  if h.emergency or h.review_state<>'simulated_approved' or h.approval is null then raise serialization_failure; end if;
  if op in ('prepare','release') and (k<>'doctor' or h.approval->>'doctor_id'<>a::text or h.approval->>'doctor_session'<>(care_private.ctx()->>'session')) then raise insufficient_privilege; end if;
  if op='acknowledge' and k<>'patient' then raise insufficient_privilege; end if;
  if (b->>'operation_id')::uuid is null or b->>'request_sha256' is null then raise check_violation; end if;
  select * into prior from care_private.delivery_events where case_id=cid and assignment_revision=ar and operation_id=(b->>'operation_id')::uuid;
  event_name:=case op when 'prepare' then 'prepared' when 'release' then 'released' else 'acknowledged' end;
  if prior.id is not null then
   if prior.actor<>a or prior.role<>k or prior.action<>event_name or prior.request_sha256 is distinct from b->>'request_sha256' then raise serialization_failure; end if;
   select * into d from care_private.delivery_heads where id=prior.id for update;
   if not care_private.delivery_access(d.id) then raise serialization_failure; end if;
  elsif op='prepare' then
   if exists(select 1 from care_private.delivery_heads where case_id=cid and assignment_revision=ar and approval_sequence=h.sequence)
   or (select count(*) from care_private.delivery_heads where case_id=cid and assignment_revision=ar)>=8 then raise serialization_failure; end if;
   select * into r from care_private.review_revisions where case_id=cid and assignment_revision=ar and revision=h.content_revision;
   if r.id is distinct from (b->>'review_revision_id')::uuid or r.content_sha256 is distinct from b->>'review_content_sha256'
   or (r.content->'selection'->>'include_mock_treatment') is distinct from 'true'
   or jsonb_array_length(r.content->'source_draft'->'mock_treatment_proposals')<>1
   or r.content->'source_draft'->'mock_treatment_proposals'->0->>'id'<>'mock_care' then raise serialization_failure; end if;
   if (b->>'approval_canonical')::jsonb is distinct from h.approval
   or encode(sha256(convert_to(b->>'approval_canonical','UTF8')),'hex') is distinct from b->>'approval_sha256' then raise serialization_failure; end if;
   v:=b->'content'; raw:=b->>'canonical_content'; stamp:=(v->>'issued_at')::bigint;
   expected:=jsonb_build_object('contract','ezcare.demo-prescription.0.4.3.1','label','SIMULATED — NOT VALID FOR MEDICAL USE.',
    'prescription_id',b->>'operation_id','case_id',cid,'patient_profile',c.patient_profile,
    'patient_ref','SYNTHETIC-PATIENT:'||c.patient_id,'doctor_ref','SYNTHETIC-DOCTOR:'||c.doctor_id,
    'approved_revision',h.content_revision,'approved_proposal','mock_care','issued_at',stamp,
    'expires_at',floor(extract(epoch from c.access_expires))::bigint,
    'medication_placeholder','FICTIONAL MEDICATION PLACEHOLDER: imaginary display token only; no real medicine or regimen.',
    'care_placeholder','FICTIONAL CARE PLACEHOLDER: imaginary display-care token only; no real-world action.',
    'caution','Software demonstration only. No dose, route, frequency, duration or clinical instruction is supplied.',
    'fictional',true,'valid_for_medical_use',false,'clinical_execution_enabled',false);
   if stamp is null or abs(extract(epoch from clock_timestamp())-stamp)>60 or stamp>=extract(epoch from c.access_expires)
   or v is distinct from expected or raw::jsonb is distinct from v
   or encode(sha256(convert_to(raw,'UTF8')),'hex') is distinct from b->>'artifact_sha256' then raise check_violation; end if;
   insert into care_private.delivery_heads(id,case_id,assignment_revision,approval_sequence,approval,approval_sha256,artifact_sha256)
   values((b->>'operation_id')::uuid,cid,ar,h.sequence,h.approval,b->>'approval_sha256',b->>'artifact_sha256') returning * into d;
   insert into care_private.delivery_bodies values(d.id,cid,ar,v,raw);
   insert into care_private.delivery_events(id,case_id,assignment_revision,revision,operation_id,actor,role,action,request_sha256,artifact_sha256)
   values(d.id,cid,ar,1,(b->>'operation_id')::uuid,a,k,event_name,b->>'request_sha256',d.artifact_sha256);
  else
   select * into d from care_private.delivery_heads where id=(b->>'prescription_id')::uuid and case_id=cid and assignment_revision=ar for update;
   if d.id is null or not care_private.delivery_access(d.id) or d.artifact_sha256 is distinct from b->>'artifact_sha256'
   or d.revision is distinct from (b->>'expected_revision')::int or b->>'confirmed' is distinct from 'true' then raise serialization_failure; end if;
   if op='release' then
    if d.state<>'prepared' or d.approval_sha256 is distinct from b->>'approval_sha256' then raise serialization_failure; end if;
    update care_private.delivery_heads set state='released',revision=revision+1,released_at=clock_timestamp() where id=d.id returning * into d;
   else
    if d.state<>'released' or c.patient_id<>a then raise serialization_failure; end if;
    update care_private.delivery_heads set state='acknowledged',revision=revision+1,acknowledged_at=clock_timestamp() where id=d.id returning * into d;
   end if;
   insert into care_private.delivery_events(id,case_id,assignment_revision,revision,operation_id,actor,role,action,request_sha256,artifact_sha256)
   values(d.id,cid,ar,d.revision,(b->>'operation_id')::uuid,a,k,event_name,b->>'request_sha256',d.artifact_sha256);
  end if;
 else
  select * into d from care_private.delivery_heads where case_id=cid and assignment_revision=ar order by created_at desc limit 1;
 end if;
 if d.id is null or (d.state='prepared' and k='patient') then return jsonb_build_object('status','not_released','revision',0); end if;
 if not care_private.delivery_access(d.id) then return jsonb_build_object('status','invalidated','revision',d.revision); end if;
 select content into v from care_private.delivery_bodies where id=d.id;
 if v is null then raise serialization_failure; end if;
 result:=jsonb_build_object('status',d.state,'revision',d.revision,'prescription',v,'artifact_sha256',d.artifact_sha256,
  'released_at',d.released_at,'acknowledged_at',d.acknowledged_at);
 if k='doctor' then
  result:=result||jsonb_build_object('approval_sha256',d.approval_sha256,'audit',
   (select jsonb_agg(to_jsonb(e) order by revision) from care_private.delivery_events e where id=d.id));
 end if;
 return result;
end $$;

grant execute on function care_private.delivery_access(uuid),care_private.delivery_dispatch(jsonb) to ezcare_care_runtime;
grant select on care_private.delivery_heads,care_private.delivery_bodies,care_private.delivery_events to ezcare_care_runtime;
reset role;

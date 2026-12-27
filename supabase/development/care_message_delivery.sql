do $$ begin
    if current_database()<>'ezcare_clinical_synthetic' then raise insufficient_privilege; end if;
end $$;
set local role ezcare_care_owner;
create table care_private.case_read_receipts (
    case_id uuid not null references care_private.cases on delete cascade,
    assignment_revision integer not null,
    actor uuid not null,
    sequence integer not null check (sequence between 0 and 64),
    read_at timestamptz not null default clock_timestamp(),
    primary key (case_id,assignment_revision,actor)
);
create table care_private.case_report_shares (
    message_id uuid primary key references care_private.case_messages on delete cascade,
    case_id uuid not null references care_private.cases on delete cascade,
    assignment_revision integer not null,
    report_index integer not null check (report_index between 0 and 1),
    review_revision integer not null check (review_revision > 0)
);
alter table care_private.case_read_receipts enable row level security;
alter table care_private.case_read_receipts force row level security;
alter table care_private.case_report_shares enable row level security;
alter table care_private.case_report_shares force row level security;
create policy receipt_own_case on care_private.case_read_receipts to ezcare_care_owner
    using (actor=care_private.actor() and care_private.review_access(case_id,assignment_revision))
    with check (actor=care_private.actor() and care_private.review_access(case_id,assignment_revision));
create policy share_own_case on care_private.case_report_shares to ezcare_care_owner
    using (care_private.review_access(case_id,assignment_revision))
    with check (care_private.review_access(case_id,assignment_revision));

create function care_private.case_message_delivery(p jsonb)
returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare
    body jsonb := p->'body';
    action text := p->>'action';
    cid uuid := (body->>'case_id')::uuid;
    ar integer := (body->>'assignment_revision')::integer;
    actor_id uuid := care_private.actor();
    seq integer := (body->>'sequence')::integer;
    rid integer := (body->>'report_index')::integer;
    message_key uuid := (body->>'message_id')::uuid;
    proof jsonb;
    prior integer;
    message_row care_private.case_messages;
    share care_private.case_report_shares;
begin
    if actor_id is null or action is null or not care_private.review_access(cid,ar) then raise insufficient_privilege; end if;
    if action<>'status' then
        perform pg_advisory_xact_lock(hashtextextended(cid::text,442));
        perform 1 from care_private.cases where id=cid and revision=ar for update;
        if not found or not care_private.review_access(cid,ar) then raise insufficient_privilege; end if;
    end if;
    if action='mark_read' then
        if seq is null or seq not between 1 and 64 or not exists(
            select 1 from care_private.case_messages m where m.case_id=cid and m.assignment_revision=ar and m.sequence=seq
        ) then raise check_violation; end if;
        insert into care_private.case_read_receipts(case_id,assignment_revision,actor,sequence)
            values(cid,ar,actor_id,seq)
        on conflict (case_id,assignment_revision,actor) do update set sequence=excluded.sequence,read_at=clock_timestamp()
        where case_read_receipts.sequence<excluded.sequence;
    elsif action in ('share','report') then
        if exists (select 1 from care_private.review_heads h where h.case_id=cid
            and h.assignment_revision=ar and h.emergency) then raise insufficient_privilege; end if;
        if action='report' then
            select * into share from care_private.case_report_shares s
                where s.case_id=cid and s.assignment_revision=ar and s.message_id=message_key;
            if not found then raise insufficient_privilege; end if;
            return jsonb_build_object('report_index',share.report_index,'review_revision',share.review_revision);
        end if;
        if rid is null or rid not between 0 and 1 then raise check_violation; end if;
        select payload.content->'sources'->'reports'->rid into proof from care_private.payloads payload where case_id=cid;
        if proof is null or proof is distinct from body->'report_proof'
            or (proof->>'expires_at')::bigint <= extract(epoch from clock_timestamp()) then raise insufficient_privilege; end if;
        perform care_private.case_note(jsonb_build_object('action','message','body',body||jsonb_build_object(
            'synthetic',true,'note','Shared sample report transcription '||(rid+1)::text||'.')));
        select m.* into strict message_row from care_private.case_messages m join care_private.review_events e
            on (m.case_id,m.assignment_revision,m.sequence)=(e.case_id,e.assignment_revision,e.sequence)
            where m.case_id=cid and m.assignment_revision=ar and e.operation_id=(body->>'operation_id')::uuid
                and m.actor=actor_id and e.actor=actor_id;
        insert into care_private.case_report_shares(message_id,case_id,assignment_revision,report_index,review_revision)
            values(message_row.id,cid,ar,rid,(proof->>'review_revision')::integer) on conflict (message_id) do nothing;
    elsif action<>'status' then raise insufficient_privilege;
    end if;
    select r.sequence into prior from care_private.case_read_receipts r
        where r.case_id=cid and r.assignment_revision=ar and r.actor=actor_id;
    return jsonb_build_object(
        'unread_messages',(select count(*) from care_private.case_messages m where m.case_id=cid
            and m.assignment_revision=ar and m.actor<>actor_id and m.sequence>coalesce(prior,0)),
        'attachments',coalesce((select jsonb_object_agg(s.message_id::text,jsonb_build_object(
            'report_index',s.report_index,'review_revision',s.review_revision)) from care_private.case_report_shares s
            where s.case_id=cid and s.assignment_revision=ar),'{}'::jsonb));
end $$;
revoke all on function care_private.case_message_delivery(jsonb) from public;
grant execute on function care_private.case_message_delivery(jsonb) to ezcare_care_runtime;
reset role;

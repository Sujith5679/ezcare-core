do $$ begin
    if current_database()<>'ezcare_clinical_synthetic' then raise insufficient_privilege; end if;
end $$;
set local role ezcare_care_owner;

create function care_private.case_note(p jsonb)
returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare
    b jsonb := p->'body';
    cid uuid := (b->>'case_id')::uuid;
    ar integer := (b->>'assignment_revision')::integer;
    actor uuid := care_private.actor();
    role text := care_private.kind();
    head care_private.review_heads;
    content text := trim(b->>'note');
    operation uuid := (b->>'operation_id')::uuid;
begin
    if p->>'action' <> 'message' or actor is null or role not in ('patient','doctor')
        or not care_private.review_access(cid,ar) then raise insufficient_privilege; end if;
    if b->>'synthetic' is distinct from 'true' or content is null or length(content) not between 1 and 500
        or content ~ '[[:cntrl:]@<>]' or content ~* 'https?://|www\.|\m[0-9]{6,}\M' then
        raise check_violation;
    end if;
    perform pg_advisory_xact_lock(hashtextextended(cid::text,442));
    perform 1 from care_private.cases where id=cid and revision=ar for update;
    if not found or not care_private.review_access(cid,ar) then raise insufficient_privilege; end if;
    select * into strict head from care_private.review_heads where case_id=cid and assignment_revision=ar for update;
    if head.emergency or head.consultation<>'active' or head.review_state in ('rejected','invalidated') then raise check_violation; end if;
    if exists (select 1 from care_private.review_events e join care_private.case_messages m
        on (e.case_id,e.assignment_revision,e.sequence)=(m.case_id,m.assignment_revision,m.sequence)
        where e.case_id=cid and e.assignment_revision=ar and e.operation_id=operation and e.actor=actor
        and e.action='case_note' and m.text=content) then
        return care_private.review_dispatch(jsonb_build_object('action','state','body',b));
    end if;
    if (b->>'expected_sequence')::integer <> head.sequence or head.sequence>=64 then raise serialization_failure; end if;
    if (select count(*) from care_private.case_messages where case_id=cid and assignment_revision=ar)>=40 then raise check_violation; end if;
    insert into care_private.case_messages(case_id,assignment_revision,sequence,actor,role,kind,code,text)
        values(cid,ar,head.sequence+1,actor,role,'consultation','case_note',content);
    update care_private.review_heads set sequence=head.sequence+1,context_revision=head.context_revision+1,
        review_state='pending',approval=null where case_id=cid and assignment_revision=ar;
    insert into care_private.review_events(case_id,assignment_revision,sequence,operation_id,actor,role,action)
        values(cid,ar,head.sequence+1,operation,actor,role,'case_note');
    return care_private.review_dispatch(jsonb_build_object('action','state','body',b));
end $$;

revoke all on function care_private.case_note(jsonb) from public;
grant execute on function care_private.case_note(jsonb) to ezcare_care_runtime;
reset role;

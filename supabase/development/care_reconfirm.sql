do $$ begin
    if current_database() <> 'ezcare_clinical_synthetic' then raise insufficient_privilege; end if;
end $$;
set local role ezcare_care_owner;

create or replace function care_private.review_access(cid uuid, ar int, doctor_only boolean default false)
returns boolean language sql stable set search_path=pg_catalog as $$
    select exists(
        select 1 from care_private.cases c join memory_private.profiles p on p.id=c.source_profile
        where c.id=cid and c.revision=ar and c.state='assigned' and c.consent
            and c.access_expires>clock_timestamp() and c.patient_expires>clock_timestamp()
            and care_private.eligible(c.doctor_id,c.doctor_revision,c.verification_revision)
            and p.consent and p.revision=c.source_revision and p.consent_epoch=c.source_epoch
            and ((care_private.kind()='doctor' and c.doctor_id=care_private.actor())
                or (not doctor_only and care_private.kind()='patient' and c.patient_id=care_private.actor()
                    and c.patient_session=(care_private.ctx()->>'session')::uuid))
    );
$$;

create function care_private.reconfirm_case(p jsonb)
returns jsonb language plpgsql security invoker set search_path=pg_catalog as $$
declare
    body jsonb := p->'body';
    cid uuid := (body->>'case_id')::uuid;
    actor_id uuid := care_private.actor();
    session_id uuid := (care_private.ctx()->>'session')::uuid;
    session_expiry timestamptz := to_timestamp((care_private.ctx()->>'expires')::bigint);
    profile_id uuid := coalesce(care_private.ctx()->>'family_profile', care_private.ctx()->>'profile')::uuid;
    operation_id uuid := (body->>'operation_id')::uuid;
    current_case care_private.cases;
    review jsonb;
    review_request jsonb;
begin
    if p->>'action' <> 'reconfirm' or care_private.kind() <> 'patient' or actor_id is null
        or body->>'confirmed' is distinct from 'true' or operation_id is null
        or session_id is null or session_expiry <= clock_timestamp() then
        raise insufficient_privilege;
    end if;
    perform pg_advisory_xact_lock(hashtextextended(actor_id::text,441));
    perform pg_advisory_xact_lock(hashtextextended(cid::text,442));
    select * into strict current_case from care_private.cases where id=cid for update;
    if current_case.patient_id <> actor_id or current_case.patient_profile is distinct from profile_id
        or current_case.state <> 'assigned' or not current_case.consent
        or current_case.revision is distinct from (body->>'expected_revision')::integer
        or current_case.access_expires <= clock_timestamp() then
        raise insufficient_privilege;
    end if;
    perform care_private.lock_doctor(current_case.doctor_id);
    if not care_private.eligible(current_case.doctor_id,current_case.doctor_revision,current_case.verification_revision)
        or not exists (
            select 1 from memory_private.profiles source where source.id=current_case.source_profile
                and source.consent and source.revision=current_case.source_revision
                and source.consent_epoch=current_case.source_epoch
        ) then raise insufficient_privilege; end if;
    if current_case.patient_session is not distinct from session_id then
        return to_jsonb(current_case)-'last_fingerprint';
    end if;
    if jsonb_array_length(current_case.events) >= 20 then raise check_violation; end if;
    update care_private.cases set patient_session=session_id, patient_expires=session_expiry,
        consent_revision=consent_revision+1,
        events=events||jsonb_build_array(jsonb_build_object('state','reconfirmed','actor',actor_id,
            'session',session_id,'operation',operation_id,'at',clock_timestamp()))
        where id=cid returning * into current_case;
    review_request := jsonb_build_object('case_id',cid,'assignment_revision',current_case.revision);
    review := care_private.review_dispatch(jsonb_build_object('action','state','body',review_request));
    if (review->>'emergency')::boolean then raise check_violation; end if;
    if review->>'review_state'='simulated_approved' then
        perform care_private.review_dispatch(jsonb_build_object('action','invalidate_approval',
            'body',review_request||jsonb_build_object('expected_sequence',review->'sequence','operation_id',operation_id)));
    end if;
    return to_jsonb(current_case)-'last_fingerprint';
end $$;

revoke all on function care_private.reconfirm_case(jsonb) from public;
grant execute on function care_private.reconfirm_case(jsonb) to ezcare_care_runtime;
reset role;

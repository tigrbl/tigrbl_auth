from tba_concrete_credential_recovery_code_set.batch import issue_batch, redeem_code


def test_scope_rotation_throttle_and_single_use():
    batch = issue_batch("tenant:user")
    assert len(set(batch.codes)) == len(set(batch.digests)) == 10
    assert batch.codes[0] not in repr(batch)
    active = set(batch.digests)

    def try_code(code, scope="tenant:user", allowed=True):
        def consume(digest):
            if digest not in active:
                return False
            active.remove(digest)
            return True

        return redeem_code(scope, code, batch.digests, reserve_attempt=lambda: allowed, consume=consume)

    assert not try_code(batch.codes[0], allowed=False)
    assert not try_code(batch.codes[0], "other:user")
    assert not try_code(None)
    assert try_code(batch.codes[0].upper())
    assert not try_code(batch.codes[0])
    active.clear()
    assert not try_code(batch.codes[1])

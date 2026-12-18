from tba_codec_otpauth import encode_otpauth, parse_otpauth

value = parse_otpauth("otpauth://totp/demo?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
assert parse_otpauth(encode_otpauth(value, allow_export=True)) == value

assert value.profile.period == 30

from __future__ import annotations


def test_all_concrete_implementations_inherit_05_bases() -> None:

    import tba_concrete_authorization_policy_attributes_mapping as attributes
    import tba_concrete_authorization_policy_combiner_default as combining
    import tba_concrete_authorization_policy_evaluators_default as evaluators
    import tba_concrete_authorization_policy_obligations as obligations
    import tba_concrete_authorization_policy_rules as rules
    from tba_concrete_administrator_identity import AdminIdentity
    from tba_concrete_client_identity import ClientIdentity
    from tba_concrete_device_identity import DeviceIdentity
    from tba_concrete_machine_identity import MachineIdentity
    from tba_concrete_service_identity import ServiceIdentity
    from tba_concrete_user_identity import UserIdentity
    from tba_concrete_workload_identity import WorkloadIdentity
    from tba_concrete_credential_api_key import ApiKeyCredential
    from tba_concrete_credential_client_secret import ClientSecretCredential
    from tba_concrete_credential_dpop_key import DpopKeyCredential
    from tba_concrete_credential_mfa import MfaCredential
    from tba_concrete_mfa_factor import MfaFactor
    from tba_concrete_credential_mtls_certificate import MtlsCertificateCredential
    from tba_concrete_credential_passkey import PasskeyCredential
    from tba_concrete_credential_password import PasswordCredential
    from tba_concrete_credential_password_reset import PasswordResetCredential
    from tba_concrete_passwordless_credential import PasswordlessCredential
    from tba_concrete_service_credential import ServiceCredential
    from tba_concrete_credential_service_key import ServiceKeyCredential
    from tba_concrete_webauthn_credential import WebAuthnCredential
    from tba_concrete_mdoc_credential import MdocCredential
    from tba_concrete_sd_jwt_vc_credential import SdJwtVcCredential
    import tba_concrete_authorization_scope_set_matcher as scopes
    import tba_provider_claims_local as claims
    import tba_concrete_pairwise_subject_identifier as pairwise_subjects
    import tba_concrete_public_subject_identifier as public_subjects
    from tba_bases_authorization_policy import (
        AdviceHandlerBase,
        AttributeResolverBase,
        AttributeSelectorBase,
        ConditionEvaluatorBase,
        ObligationHandlerBase,
        PolicyCombinerBase,
        PolicyRuleBase,
        RuleEvaluatorBase,
    )
    from tba_bases_identity_model import CredentialBase, IdentityBase
    from tba_bases_authorization_policy import ScopeMatcherBase
    from tba_bases_claim import ClaimsProviderBase
    from tba_bases_digital_credential import CredentialFormatBase
    from tba_bases_identity_model import SubjectIdentifierStrategyBase

    groups = {
        IdentityBase: [
            AdminIdentity,
            ClientIdentity,
            DeviceIdentity,
            MachineIdentity,
            ServiceIdentity,
            UserIdentity,
            WorkloadIdentity,
        ],
        CredentialBase: [
            ApiKeyCredential,
            ClientSecretCredential,
            DpopKeyCredential,
            MfaCredential,
            MfaFactor,
            MtlsCertificateCredential,
            PasskeyCredential,
            PasswordCredential,
            PasswordResetCredential,
            PasswordlessCredential,
            ServiceCredential,
            ServiceKeyCredential,
            WebAuthnCredential,
        ],
        CredentialFormatBase: [MdocCredential, SdJwtVcCredential],
        PolicyRuleBase: [getattr(rules, name) for name in rules.__all__],
        AttributeResolverBase: [attributes.MappingAttributeResolver],
        AttributeSelectorBase: [attributes.MappingAttributeSelector],
        PolicyCombinerBase: [combining.DefaultPolicyCombiner],
        ConditionEvaluatorBase: [evaluators.DefaultConditionEvaluator],
        RuleEvaluatorBase: [evaluators.DefaultRuleEvaluator],
        ObligationHandlerBase: [
            obligations.NoopObligationHandler,
            obligations.CollectingObligationHandler,
        ],
        AdviceHandlerBase: [
            obligations.NoopAdviceHandler,
            obligations.CollectingAdviceHandler,
        ],
        ScopeMatcherBase: [scopes.ScopeSetMatcher],
        ClaimsProviderBase: [claims.LocalClaimsProvider],
        SubjectIdentifierStrategyBase: [
            public_subjects.PublicSubjectIdentifierStrategy,
            pairwise_subjects.PairwiseSubjectIdentifierStrategy,
        ],
    }
    for base, implementations in groups.items():
        for implementation in implementations:
            assert issubclass(implementation, base), implementation.__name__

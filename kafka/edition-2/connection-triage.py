"""Chapter 070. Classify normalized evidence from one SASL_SSL attempt."""
STAGES = ("resolution", "TCP", "TLS", "SASL", "authorization")
ERRORS = {
    "UnknownHostException": (0, "name resolution"),
    "SSLHandshakeException": (2, "TLS handshake"),
    "SslAuthenticationException": (2, "TLS handshake"),
    "SaslAuthenticationException": (3, "SASL authentication"),
    "GroupAuthorizationException": (4, "group authorization"),
    "TopicAuthorizationException": (4, "topic authorization"),
}


def classify(passed, error):
    """passed is an ordered tuple of confirmed stages from this attempt."""
    if not isinstance(passed, tuple) or passed != STAGES[:len(passed)]:
        raise ValueError("Use a contiguous sequence of confirmed stages")
    if not isinstance(error, str) or not error.strip():
        raise ValueError("Supply an exception name")
    if error not in ERRORS:
        return "unresolved: collect the underlying cause"
    index, finding = ERRORS[error]
    if len(passed) > index:
        return "conflict: separate endpoints and attempts"
    if len(passed) < index:
        return "incomplete: confirm earlier stages"
    return finding


CASES = {
    "A": ((), "UnknownHostException"),
    "B": (("resolution", "TCP"), "SSLHandshakeException"),
    "C": (("resolution", "TCP", "TLS"), "SaslAuthenticationException"),
    "D": (("resolution", "TCP", "TLS", "SASL"), "GroupAuthorizationException"),
}


if __name__ == "__main__":
    for label, evidence in CASES.items():
        print(label, "|", classify(*evidence))

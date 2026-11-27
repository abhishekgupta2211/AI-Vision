"""Timings shared by every component (seconds). Values follow the decision log; changing one needs a decision."""
SESSION_IDLE_S = 12 * 3600          # D-077 idle timeout
SESSION_ABSOLUTE_S = 14 * 86400     # D-077 absolute lifetime
REAUTH_WINDOW_S = 10 * 60           # D-078 step-up window
REGISTRATION_TOKEN_TTL_S = 24 * 3600
PAIRING_CODE_TTL_S = 15 * 60        # D-134
PAIRING_CODE_MAX_ATTEMPTS = 5       # D-134 burn after 5 failures
MATCH_CODE_MAX_ATTEMPTS = 3         # D-134 three wrong confirmations reject the pairing
DEVICE_TOKEN_TTL_S = 600            # D-134 dt+jwt lifetime
VIEW_TICKET_TTL_S = 12 * 60         # D-149
PUBLISH_TICKET_TTL_S = 24 * 3600    # D-149
AI_TICKET_TTL_S = 6 * 3600          # D-149
EDGE_OFFLINE_AFTER_S = 65           # P3 gate: silent loss shown offline within 65 s

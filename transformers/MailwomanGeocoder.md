Calls a self-hosted [Mailwoman](https://mailwoman.post) HTTP API (`http://localhost:9895` by default) to parse, geocode, reverse geocode, or standardize postal addresses offline.

Populates structured `mailwoman_*` output attributes (`mailwoman_lat`, `mailwoman_lon`, `mailwoman_resolution_tier`, `mailwoman_epistemic_status`, `mailwoman_standardized`, and parsed address components), optionally assigns WGS-84 (`LL84`) point geometry, and routes validation, transport, HTTP, or unmatched-address errors to `<Rejected>`.

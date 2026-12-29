Connects FME Form and FME Flow to [Mailwoman](https://mailwoman.post) — the offline address intelligence platform (`http://localhost:9895` by default) — to parse, geocode, reverse geocode, and standardize international addresses inside your own network with no per-lookup fees or outbound customer data.

### Operations

- **`geocode`** (`POST /geocode`): Resolves an address string to WGS-84 (`LL84`) coordinates, resolution tier, epistemic status, and optional standardized fields.
- **`parse`** (`POST /parse`): Splits an unstructured international address into structured component attributes (`mailwoman_house_number`, `mailwoman_street`, `mailwoman_locality`, `mailwoman_region`, `mailwoman_postcode`, `mailwoman_country`).
- **`reverse`** (`POST /reverse`): Resolves input latitude/longitude attributes (or point geometry) into containing administrative hierarchy attributes.
- **`standardize`** (`POST /standardize`): Formats and standardizes an address against `national`, `usps-pub28`, `afnor-nf-z-10-011`, `din-5008`, or `upu-s42` postal rules.

### Ports

- **`Input`**: Features carrying an address attribute (`geocode`, `parse`, `standardize`) or coordinates/point geometry (`reverse`).
- **`Output`**: Enriched features with `mailwoman_*` attributes and optional `LL84` point geometry.
- **`<Rejected>`**: Features that failed validation, transport, HTTP, or unmatched-address checks (when **Reject Unmatched Features** is `Yes`), tagged with `mailwoman_error`, `fme_rejection_code`, and `fme_rejection_message`.

### Output Attributes

Populates `mailwoman_lat`, `mailwoman_lon`, `mailwoman_resolution_tier`, `mailwoman_epistemic_status`, `mailwoman_standardized`, `mailwoman_house_number`, `mailwoman_street`, `mailwoman_locality`, `mailwoman_region`, `mailwoman_postcode`, `mailwoman_country`, and `mailwoman_error`.

# Mailwoman (sister-software.mailwoman) changes

## 0.1.0

* Initial release of the `sister-software.mailwoman` FME Package.
* Added the `MailwomanGeocoder` custom transformer (`sister-software.mailwoman.MailwomanGeocoder`, version 1) supporting `geocode`, `parse`, `reverse`, and `standardize` operations against a self-hosted Mailwoman HTTP API.
* Added WGS-84 (`LL84`) point geometry assignment, structured `mailwoman_*` output attributes, and `<Rejected>` error port routing with `fme_rejection_code` and `fme_rejection_message`.
* Bundled the pure-Python `mailwoman_fme` wheel with zero external runtime dependencies for offline installation in FME Form and FME Flow.

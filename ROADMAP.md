# Roadmap

These are directions, not commitments. This is a spare-time project, and priorities follow research needs.

## Near term
- **SDMX sources.** Evaluate [sdmx1](https://github.com/khaeru/sdmx) (Apache-2.0) for the ECB, Eurostat, BIS and
  OECD adapters, keeping the existing conditional-GET and validation layer.
- **Linux scheduling.** A generator for systemd timer units, alongside the documented cron example.
- **Release calendar.** Broader coverage of official calendars for the international sources.
- **Windows.** Verify and document `macro` on Windows. The scheduler would need Task Scheduler.

## Medium term
- **More historical vintages,** where the publisher's terms allow storage, such as other national statistics
  offices' real-time databases. ALFRED and the Philadelphia Fed Real-Time Data Set stay excluded unless their terms
  allow it.
- **Notebook examples** that use the study framework.
- **Forward evaluation.** Accumulated forward-observed revisions make the uncertainty ranges testable on data this
  tool saw arrive.

## Not planned
- A hosted service, user accounts, telemetry or paid data.
- Trading, order execution or portfolio management.
- Composite "economic health" scores, country rankings, or probabilities without a calibrated methodology.

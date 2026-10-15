# Roadmap

Blocked on data (each needs one reachable, openly licensed source):
- 1.5 utility IRP EV forecasts vs observed adoption
- 3.1 large-load vs generation interconnection timelines (LBNL's queue data has no load
  requests by design; ERCOT's monthly large-load status reports are the nearest source)
- 3.2 / 3.7 announced data center capacity vs utility forecasts
- 6.1 empirical H2 on real allocated interconnection costs

Validation:
- the saturation metric on a sample of NREL SMART-DS feeders from the OEDI data lake
  (CONTRIBUTING.md item 1); track V.3 ran the one feeder reachable
- H1 on public circuits, and per-transformer coordination under forecast error
  (CONTRIBUTING.md item 2)
- written confirmation from the ACN-Data maintainers that redistributing derived summary
  statistics is acceptable (data/derived/README.md)

Literature not yet searched (LITERATURE.md lists what each could change):
- measured service-transformer loading from utility smart-meter studies
- field results from managed-charging pilots that coordinate at the service transformer

Model extensions:
- mid-line voltage regulators and capacitor banks, to remove the short-feeder bias
- three-phase unbalanced flow for single-phase service transformers
- pre-aged transformers and pad-mount enclosure temperature in track R.2
- sub-hourly design days, using the 1.7 sharpening factor as the first correction
- marginal, time-varying emissions factors in 2.4

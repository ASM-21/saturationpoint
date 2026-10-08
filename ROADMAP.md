# Roadmap

Blocked on data (each needs one reachable, openly licensed source):
- 1.5 utility IRP EV forecasts vs observed adoption
- 3.1 large-load vs generation interconnection timelines (LBNL's queue data has no load
  requests by design; ERCOT's monthly large-load status reports are the nearest source)
- 3.2 / 3.7 announced data center capacity vs utility forecasts
- 6.1 empirical H2 on real allocated interconnection costs

Validation:
- the saturation metric on NREL SMART-DS feeders (CONTRIBUTING.md item 1)
- written confirmation from the ACN-Data maintainers that redistributing derived summary
  statistics is acceptable (data/derived/README.md)

Literature not yet searched (LITERATURE.md lists what each could change):
- UK trials Electric Nation, CrowdCharge and Low Carbon London
- cold-climate heat pump field data (NEEP, NRCan, Minnesota CEE) and Deetjen et al.
- demand-response program cost studies (Brattle, LBNL)
- a Department of Energy primary source on HEEHRA rebate status

Model extensions:
- mid-line voltage regulators and capacitor banks, to remove the short-feeder bias
- three-phase unbalanced flow for single-phase service transformers
- transformer thermal aging (IEEE C57.91) as a fourth constraint alongside nameplate,
  replacing the 120% sensitivity bound with a thermal criterion
- sub-hourly design days, using the 1.7 sharpening factor as the first correction
- a transformer-aware and heat-pump-aware managed charging schedule
- marginal, time-varying emissions factors in 2.4

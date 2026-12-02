# ALPMEMA: Grassland management in Alpine and Caucasus test sites

Mountain grasslands and meadows are important ecosystems, which require regular, low-intensity human management. They are threatened both by underuse, which leads to encroaching by woody vegetation, and by management intensification, which can destroy their unique biodiversity. Funded by the **Biodiversa+** program, ALPMEMA (**ALP**ine mountain hay **ME**adows **MA**nagement) is a research project aiming to identify best management practices over mountain hay meadows. As part of the ALPMEMA project, this portal presents the estimated number of management events and their intensity obtained with satellite imagery over 9 test sites.

## Data and methods

The results presented are obtained on data acquired in 2023, over 9 sites in Austria and Armenia. The sites were chosen to represent the diversity in management practices in the different regions.

### Grassland Management Units (GMU) delineation

**PlanetScope** imagery from August and September was used to create the GMUs (the visible polygons), using eCognition Developer. This imagery was also used to categorize the created GMUs between simple grasslands and complex grasslands, the latter containing sparse woody vegetation.

<details>
<summary>How are GMUs created?</summary>

<figure>
  <img src="./images/eCog_workflow.png" width="100%">
  <figcaption>eCognition workflow for delineation and categorization.</figcaption>
</figure>

</details>

### Management intensity

**Harmonized Landsat Sentinel-2 (HLS)** data, merging observations from both HLSL30 (Landsat) and HLSS30 (Sentinel-2) to extract NDVI time-series over the generated grassland management units. We applied topographic correction to the imagery, using the Sun-Canopy-Sensor with Cosine (SCSC) algorithm. We used the approach developed by (Schwieder et al. 2022) to detect and count management events in the time-series.

<details>
<summary>Event detection</summary>

<figure>
  <img src="./images/Envelope.png" width="100%">
  <figcaption>Envelope.</figcaption>
</figure>

<figure>
  <img src="./images/Event_Detection.png" width="100%">
  <figcaption>Detection.</figcaption>
</figure>

</details>

## How to read the map

Pick a country and a site, then choose a metric to colour the fields by.
Click a field to see its NDVI time series; red dotted lines mark the detected management dates.

## Metrics

- **Number of events**: Number of detected management events.
- **Integral**: Management intensity proxy, which measures the cumulated impact of detected events by estimating the deviation of the time-series compared to the undisturbed phenology created by these events (higher = more intense management).
- **Biomass ratio**: Total deviation from the undisturbed phenology in the NDVI time-series (lower values indicate more intensive management, and 1 represents a perfectly undisturbed grassland).
- **Management activity**: Detected management activity (no activity → diffuse (potential grazing) → intense (detected events)). The diffuse category is estimated from management units without detected events, but with a biomass ratio lower than a threshold.

## Citations

Trimble Geospatial, 2025. eCognition Developer User Guide.

Soenen, S.A., Peddle, D.R., Coburn, C.A., 2005. SCS+C: a modified Sun-canopy-sensor topographic correction in forested terrain. IEEE Trans. Geosci. Remote Sensing 43, 2148–2159. https://doi.org/10.1109/TGRS.2005.852480

Schwieder, M., Wesemeyer, M., Frantz, D., Pfoch, K., Erasmi, S., Pickert, J., Nendel, C., Hostert, P., 2022. Mapping grassland mowing events across Germany based on combined Sentinel-2 and Landsat 8 time series. Remote Sensing of Environment 269, 112795. https://doi.org/10.1016/j.rse.2021.112795

Colour maps: Fabio Crameri's
[Scientific colour maps](https://www.fabiocrameri.ch/colourmaps/):
Crameri, F. (2018), Geodynamic diagnostics, scientific visualisation and StagLab 3.0, Geosci. Model Dev., 11, 2541-2562, https://doi.org/10.5194/gmd-11-2541-2018

## FundingSoenen, S.A., Peddle, D.R., Coburn, C.A., 2005. SCS+C: a modified Sun-canopy-sensor topographic correction in forested terrain. IEEE Trans. Geosci. Remote Sensing 43, 2148–2159. https://doi.org/10.1109/TGRS.2005.852480

This research was funded by Biodiversa+, the European Biodiversity Partnership under the 2021-2022 BiodivProtect joint call for research proposals, co-funded by the European Commission (GA N°101052342) and with the funding organizations with the funding organizations Innovation Fund Denmark (Innovationsfonden, IFD), Austrian Science Fund (FWF), Deutsche Forschungsgemeinschaft e.V. (German Research Foundation, DFG) and Swedish Research Council for Environment, Agricultural Sciences and Spatial Planning (FORMAS).

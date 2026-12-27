# Temperance location on Founder

Start the normal Founder surface launcher with `--emergency-location` and the
existing `--body-snapshot` path. Use owner or emergency presentation mode.
Only enable this on the intended live Runtime source. A replay or simulated
source with fresh host timestamps can look real. The setting defaults off.
Guest, service, silent and standalone practice screens retain the manual guide.

Tap **Show GPS on screen**. Anyone looking at the display can see coordinates.
Tap **Hide GPS** or leave the room to clear the labels and stop refreshing.
The view reads a local file once per second. It sends nothing to the phone,
writes no position history and does not change Runtime's own journal policy.

## Reading the display

- Ages use the older of host wall-clock and monotonic observations. They
  measure receipt age, not the age of a satellite solution. Confirm the road
  and landmark independently.
- The view uses the earlier of Runtime expiry and three seconds. An aging
  valid sample is marked LAST KNOWN for up to 60 seconds total. A missing,
  invalid, future or no-fix sample clears coordinates. No previous fix is
  cached. Non-ready health suppresses current status.
- This adapter expects gnss-main and gnss_fix. When present, only integer
  quality codes 1, 2, 4 and 5 are accepted. A carried quality code can suppress
  RMC until the next acceptable GGA.
- Course is shown for RMC observations at 5 km/h or above. GGA observations
  may report HDOP. These alternate when Runtime alternates sentences. HDOP
  is dimensionless. Only an explicit positive horizontal_accuracy_m field
  supplies a metre estimate. The current GGA/RMC adapter omits that field.

## Optional roads

Pass `--emergency-roads PATH` with a trusted, small local GeoJSON FeatureCollection
of named LineStrings. Use WGS84 longitude then latitude, two numbers per point,
properties.name up to 28 printable characters, at most 512 KiB and 4096 segments.
Split long segments before use (maximum 0.05 degrees per axis). The file loads
when the widget is created. No roads are bundled or downloaded.

A unique named road within an approximate 20 m radius appears as a nearby
candidate. This is a proximity hint only. Parallel roads, missing coverage,
overpasses and uncertain fixes can mislead. Distinct names in range suppress
the suggestion. No road is selected at or beyond 85 degrees latitude, for
a last-known sample or when reported accuracy exceeds 20 m.

## Parked checks

Verify reveal and hide with networking disabled. Check both hemispheres,
a junction, an unknown road and loss of fix. Stop updates and confirm the
warning and eventual clearing. Reopen the room to verify privacy. Compare
with known signage and an independent reference before relying on hardware.
Do not place a test emergency call.

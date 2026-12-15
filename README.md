# Power Control for Home Assistant

<!-- ha-marketplace:exclude-start -->
[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=kaeon&repository=ha-power-control&category=integration)
[![Release](https://img.shields.io/github/v/release/kaeon/ha-power-control)](https://github.com/kaeon/ha-power-control/releases)
[![CI](https://github.com/kaeon/ha-power-control/actions/workflows/ci.yml/badge.svg)](https://github.com/kaeon/ha-power-control/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/github/license/kaeon/ha-power-control)](LICENSE)
<!-- ha-marketplace:exclude-end -->

**Local, priority-based load shedding with controlled restoration.** Manage household demand using your own Home Assistant power meter, KNX lights, Shelly switches, climate entities and Powercalc estimates. No runtime Python dependencies or external service required.

English · Nederlands · Italiano (integration UI and notifications)

## Features

- Delayed and urgent shedding thresholds; separate restoration threshold.
- Drag-and-drop priority order; optional automatic restore per load.
- Native lights, switches, climate, fans, humidifiers, media players, water heaters and input booleans. Climate HVAC mode is restored.
- Real power sensors or conservative per-device power estimates; automatic sensor discovery when unambiguous. Unknown power blocks restoration.
- Meter validity and freshness checks; W, kW and mW supported.
- Configurable minimum off time and anti-flapping lockout; per-device overrides for minimum off time, minimum active power, anti-flapping and expected power.
- Persistent shed list, settings and anti-flapping history across normal restarts.
- Individual events and grouped voice announcements (Piper/Google Nest, Alexa, other TTS speakers).
- Local notifications, optional phone presence filtering and quiet hours.

## Requirements

Home Assistant **2026.11 or newer** (built-in Marketplace). The CI target is Home Assistant **2026.12.2**; check the CI status before deployment. This is a custom integration, not part of Home Assistant Core or a substitute for electrical protection. Use the latest security-patched Home Assistant release.

<!-- ha-marketplace:exclude-start -->
## Installation

1. Click the Marketplace button at the top. Add the custom repository if prompted, then install Power Control.
2. Restart Home Assistant if requested.
3. Go to **Settings → Devices & services → Add integration → Power Control**.
4. Configure and test with non-critical loads before enabling load control.

Manual alternative: copy `custom_components/power_control` into your HA configuration or extract the release ZIP into that folder. Do not install alongside another integration using the `power_control` domain. Back up your HA configuration before switching from the upstream integration.

This repository can be installed as a **custom Marketplace repository**; it is not listed in the default catalog.
<!-- ha-marketplace:exclude-end -->

## Configuration

1. Select the live household power sensor (not a kWh energy sensor). Contract power only suggests initial thresholds; set suitable thresholds for your installation.
2. In **Configure → Loads and switch-off order**, choose and reorder loads. The first is switched off first.
3. Under **Power sensors and automatic restore**, select Powercalc or measured power sensors and mark loads that must remain off.
4. Under **Per-load protection**, optionally enter a conservative maximum expected W and override minimum off time, minimum active power and anti-flapping. For a load without a valid measured power value, enter a maximum estimate if it may restore.
5. Under **Advanced**, tune the thresholds using the number entities, delays, meter freshness and protections. Defaults: meter age 120 s, minimum off 300 s, 3 sheds in 30 minutes locks restoration for 60 minutes. A meter that only reports changes may need a different age limit.
6. Under **Notifications**, select phones, TTS, speakers and grouped voice announcements. Choose a Dutch TTS voice for Dutch messages.
7. Enable the master switch when ready. New installations start disabled.

Normal restore waits below the restore threshold and checks the projected load against the shed threshold. The **Try safe restore now** button bypasses the normal restore delay and lower restore threshold, but not the shed limit, valid meter requirement, minimum off time, lockout or no-restore policy. Ineligible loads do not prevent other eligible loads from restoring. A fresh meter report is required after each restoration attempt before the next load can be restored; projected demand is reserved conservatively within a restoration pass.

This controls instantaneous power. For Belgian capacity tariff management, a separate quarter-hour power forecast or energy-budget controller is needed; do not treat these thresholds as a direct quarter-hour calculation.

## Automations and TTS

Built-in grouped voice announcements speak once at the end of each shedding or restoration pass. Individual push events still carry details. For custom scripts, disable built-in voice and listen to `power_control_batch`:

```yaml
alias: Power Control - Speak shed summary
triggers:
  - trigger: event
    event_type: power_control_batch
    event_data:
      type: shed
actions:
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.living_room
      message: "{{ trigger.event.data.message }}"
```

Replace the example TTS and speaker entity IDs. Each batch contains `type`, `message` and `loads` (entity_id, load_name, power_w, confirmed). Individual `power_control_event` messages have `type`, `title`, `message`, and per-load details when applicable, including a lockout timestamp when anti-flapping blocks restoration. Confirmation refers to HA-reported entity state, not independent electrical verification. A device that has not confirmed is identified separately.

## Entities and dashboard

| Entity | Purpose |
| --- | --- |
| `switch.power_control_enabled` | Master switch |
| `switch.power_control_push_notifications` | Push notifications |
| `switch.power_control_voice_notifications` | Voice notifications |
| `number.power_control_shed_threshold` | Shed threshold (W) |
| `number.power_control_shed_delay` | Shed delay (min) |
| `number.power_control_urgent_threshold` | Urgent threshold (W) |
| `number.power_control_restore_threshold` | Restore threshold (W) |
| `sensor.power_control_status` | Current status and per-load attributes |
| `sensor.power_control_shed_at` | Scheduled shedding time |
| `sensor.power_control_loads_off` | Loads still recorded as shed |
| `sensor.power_control_headroom` | Headroom below shed threshold |
| `sensor.power_control_last_event` | Last notification |
| `button.power_control_restore_now` | Try safe restoration now |
| `button.power_control_forget_loads_off` | Forget shed records without switching on |

Optional [dashboard examples](dashboard/) are retained from upstream (Italian labels; ApexCharts is optional). Replace `sensor.YOUR_HOUSE_POWER` with your own sensor.

> [!WARNING]
> Only manage devices designed to be switched this way. Do not use the integration as a circuit breaker, safety interlock, or protection for medical, safety-critical, refrigeration or other essential equipment. Follow manufacturer minimum off times. A reported state is not proof of actual electrical isolation.

## Nederlands

Power Control schakelt verbruikers in een gekozen volgorde uit zodra je ingestelde vermogensgrens overschreden wordt. Per apparaat bepaal je of het automatisch opnieuw mag inschakelen. Configureer minimum uitschakeltijden, vermogenssensoren en anti-flapping. Meldingen en configuratie zijn beschikbaar in het Nederlands; gegroepeerde gesproken meldingen werken via je gekozen TTS-engine en speakers.

## Development

Use Python 3.14 and `pip install -r requirements_test.txt`, then `pytest -q`. CI runs tests, hassfest and HACS validation. Release only after successful checks; `./scripts/release.sh X.Y.Z`.

## Credits and license

Fork of [LucaTomei/power-control-homeassistant](https://github.com/LucaTomei/power-control-homeassistant), inspired by Home Assistant Pro Team's Power Control YAML package. Original attribution and [MIT license](LICENSE) retained.

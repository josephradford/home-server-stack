import pytest

from personal_data.ingest.health_parser import normalise_phase, parse_health_payload


def test_parse_basic_metrics():
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "step_count",
                    "data": [
                        {
                            "date": "2026-04-29 00:00:00 +1000",
                            "qty": 8500,
                            "source": "iPhone",
                        }
                    ],
                },
                {
                    "name": "active_energy",
                    "data": [
                        {
                            "date": "2026-04-29 00:00:00 +1000",
                            "qty": 2100.5,
                            "source": "Apple Watch",
                        }
                    ],
                },
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["health_metrics"]) == 2
    assert result["health_metrics"][0]["metric"] == "step_count"
    assert result["health_metrics"][0]["value"] == 8500
    assert result["health_metrics"][0]["date"] == "2026-04-29"
    assert result["health_metrics"][0]["source"] == "iPhone"


def test_parse_sleep_inline_phases():
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "data": [
                        {
                            "date": "2026-04-29 00:00:00 +1000",
                            "source": "Apple Watch",
                            "sleepAnalysis": [
                                {
                                    "value": "HKCategoryValueSleepAnalysis.asleepCore",
                                    "startDate": "2026-04-28 23:00:00 +1000",
                                    "endDate": "2026-04-29 01:30:00 +1000",
                                },
                                {
                                    "value": "HKCategoryValueSleepAnalysis.asleepDeep",
                                    "startDate": "2026-04-29 01:30:00 +1000",
                                    "endDate": "2026-04-29 03:00:00 +1000",
                                },
                            ],
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["sleep_phases"]) == 2
    assert result["sleep_phases"][0]["phase"] == "core"
    assert result["sleep_phases"][0]["hours"] == 2.5
    assert result["sleep_phases"][1]["phase"] == "deep"
    assert result["sleep_phases"][1]["hours"] == 1.5
    assert {p["kind"] for p in result["sleep_phases"]} == {"segment"}


def test_parse_sleep_aggregated():
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "aggregatedSleepAnalyses": [
                        {
                            "sleepStart": "2026-04-28 23:00:00 +1000",
                            "sleepEnd": "2026-04-29 07:00:00 +1000",
                            "source": "Apple Watch",
                            "core": 3.5,
                            "deep": 1.2,
                            "rem": 1.8,
                            "awake": 0.5,
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    phases = {p["phase"]: p["hours"] for p in result["sleep_phases"]}
    assert phases["core"] == 3.5
    assert phases["deep"] == 1.2
    assert phases["rem"] == 1.8
    assert phases["awake"] == 0.5
    assert result["sleep_phases"][0]["date"] == "2026-04-29"
    assert {p["kind"] for p in result["sleep_phases"]} == {"night"}


def test_parse_sleep_data_entries_as_analyses():
    """When no aggregatedSleepAnalyses or sleepAnalyses exist, data[] entries
    themselves may contain named stage fields."""
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "data": [
                        {
                            "date": "2026-04-29 07:00:00 +1000",
                            "source": "Apple Watch",
                            "sleepStart": "2026-04-28 23:00:00 +1000",
                            "sleepEnd": "2026-04-29 07:00:00 +1000",
                            "core": 3.0,
                            "deep": 1.5,
                            "rem": 2.0,
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    phases = {p["phase"]: p["hours"] for p in result["sleep_phases"]}
    assert phases["core"] == 3.0
    assert phases["deep"] == 1.5
    assert phases["rem"] == 2.0


def test_parse_workouts_dict_fields():
    payload = {
        "data": {
            "workouts": [
                {
                    "name": "Running",
                    "start": "2026-04-29 07:00:00 +1000",
                    "end": "2026-04-29 07:45:00 +1000",
                    "activeEnergy": {"qty": 1800, "units": "kJ"},
                    "avgHeartRate": {"qty": 155, "units": "bpm"},
                    "maxHeartRate": {"qty": 178, "units": "bpm"},
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["workouts"]) == 1
    assert result["workouts"][0]["workout_type"] == "Running"
    assert result["workouts"][0]["duration_minutes"] == 45.0
    assert result["workouts"][0]["active_energy_kj"] == 1800


def test_parse_workouts_list_fields():
    payload = {
        "data": {
            "workouts": [
                {
                    "name": "Walking",
                    "start": "2026-04-29 08:00:00 +1000",
                    "end": "2026-04-29 08:30:00 +1000",
                    "activeEnergy": [{"qty": 500, "units": "kJ"}],
                    "avgHeartRate": [{"qty": 110, "units": "bpm"}],
                    "maxHeartRate": [{"qty": 130, "units": "bpm"}],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert result["workouts"][0]["active_energy_kj"] == 500
    assert result["workouts"][0]["avg_heart_rate"] == 110


def test_parse_workouts_scalar_fields():
    payload = {
        "data": {
            "workouts": [
                {
                    "name": "Yoga",
                    "start": "2026-04-29 09:00:00 +1000",
                    "end": "2026-04-29 10:00:00 +1000",
                    "activeEnergy": 400.0,
                    "avgHeartRate": 90,
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert result["workouts"][0]["active_energy_kj"] == 400.0
    assert result["workouts"][0]["avg_heart_rate"] == 90


def test_parse_workouts_active_energy_burned_preferred():
    """activeEnergyBurned (summary total) is preferred over activeEnergy (time-series array)."""
    payload = {
        "data": {
            "workouts": [
                {
                    "name": "Running",
                    "start": "2026-04-29 07:00:00 +1000",
                    "end": "2026-04-29 07:45:00 +1000",
                    "activeEnergyBurned": {"qty": 1800, "units": "kJ"},
                    "activeEnergy": [
                        {"qty": 300, "date": "2026-04-29 07:00:00 +1000"},
                        {"qty": 350, "date": "2026-04-29 07:15:00 +1000"},
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert result["workouts"][0]["active_energy_kj"] == 1800


def test_parse_workouts_uses_duration_field():
    """When HAE provides a duration field (seconds), use it instead of calculating from start/end."""
    payload = {
        "data": {
            "workouts": [
                {
                    "name": "Running",
                    "start": "2026-04-29 07:00:00 +1000",
                    "end": "2026-04-29 07:45:00 +1000",
                    "duration": 2700,
                    "activeEnergyBurned": {"qty": 1800, "units": "kJ"},
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert result["workouts"][0]["duration_minutes"] == 45.0


def test_parse_workouts_duration_field_differs_from_calculated():
    """duration field should be used even when it differs from start/end calculation."""
    payload = {
        "data": {
            "workouts": [
                {
                    "name": "Running",
                    "start": "2026-04-29 07:00:00 +1000",
                    "end": "2026-04-29 08:00:00 +1000",
                    "duration": 1800,
                    "activeEnergyBurned": {"qty": 1200, "units": "kJ"},
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    # duration=1800s = 30 minutes, NOT 60 minutes from start/end diff
    assert result["workouts"][0]["duration_minutes"] == 30.0


def test_parse_medications_regex():
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "Medication_Lexapro",
                    "units": "tablet",
                    "data": [
                        {
                            "date": "2026-04-29 08:00:00 +1000",
                            "qty": 1,
                            "source": "Health",
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["medications"]) == 1
    assert result["medications"][0]["medication"] == "Medication_Lexapro"
    assert result["medications"][0]["quantity"] == 1
    assert result["medications"][0]["unit"] == "tablet"


def test_parse_hae_medications():
    """HAE sends medications as a top-level array in data with displayText/dosage/form/status."""
    payload = {
        "data": {
            "medications": [
                {
                    "displayText": "Aspirin",
                    "nickname": "Daily Aspirin",
                    "start": "2026-01-01 08:00:00 +1100",
                    "end": None,
                    "scheduledDate": "2026-04-29 08:00:00 +1000",
                    "form": "Tablet",
                    "status": "Taken",
                    "isArchived": False,
                    "dosage": 81,
                },
                {
                    "displayText": "Old Med",
                    "scheduledDate": "2026-04-29 09:00:00 +1000",
                    "form": "Capsule",
                    "status": "Taken",
                    "isArchived": True,
                    "dosage": 1,
                },
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["medications"]) == 1
    assert result["medications"][0]["medication"] == "Aspirin"
    assert result["medications"][0]["quantity"] == 81
    assert result["medications"][0]["unit"] == "Tablet"
    assert result["medications"][0]["status"] == "Taken"
    assert result["medications"][0]["date"] == "2026-04-29"


def test_parse_hae_medications_skipped():
    """Skipped medications are still stored so Bede can report on adherence."""
    payload = {
        "data": {
            "medications": [
                {
                    "displayText": "Vitamin D",
                    "scheduledDate": "2026-04-29 08:00:00 +1000",
                    "form": "Tablet",
                    "status": "Skipped",
                    "isArchived": False,
                    "dosage": 1,
                },
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["medications"]) == 1
    assert result["medications"][0]["status"] == "Skipped"


def test_parse_hae_medications_units_preferred_over_form():
    """HAE sends 'units' field (e.g. 'count') which should be preferred over 'form'."""
    payload = {
        "data": {
            "medications": [
                {
                    "displayText": "Aspirin",
                    "scheduledDate": "2026-04-29 08:00:00 +1000",
                    "units": "count",
                    "form": "Tablet",
                    "status": "Taken",
                    "isArchived": False,
                    "dosage": 1,
                },
            ]
        }
    }
    result = parse_health_payload(payload)
    assert result["medications"][0]["unit"] == "count"


def test_parse_state_of_mind_top_level():
    """stateOfMind is a top-level array in data, not inside metrics."""
    payload = {
        "data": {
            "stateOfMind": [
                {
                    "start": "2026-04-29 14:00:00 +1000",
                    "end": "2026-04-29 14:00:00 +1000",
                    "kind": "mood",
                    "valence": 0.7,
                    "valenceClassification": "pleasant",
                    "labels": ["Happy", "Calm"],
                    "associations": ["Work"],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["state_of_mind"]) == 1
    assert result["state_of_mind"][0]["valence"] == 0.7
    assert result["state_of_mind"][0]["kind"] == "mood"
    assert result["state_of_mind"][0]["valence_classification"] == "pleasant"
    assert result["state_of_mind"][0]["date"] == "2026-04-29"
    import json

    assert json.loads(result["state_of_mind"][0]["labels"]) == ["Happy", "Calm"]
    assert json.loads(result["state_of_mind"][0]["associations"]) == ["Work"]


def test_parse_state_of_mind_top_level_payload():
    """HAE may send stateOfMind at the payload root, not inside data."""
    payload = {
        "stateOfMind": [
            {
                "start": "2026-05-05 10:00:00 +1000",
                "kind": "mood",
                "valence": -0.3,
                "valenceClassification": "unpleasant",
                "labels": ["Anxious"],
                "associations": ["Health"],
            }
        ]
    }
    result = parse_health_payload(payload)
    assert len(result["state_of_mind"]) == 1
    assert result["state_of_mind"][0]["valence"] == -0.3
    assert result["state_of_mind"][0]["kind"] == "mood"
    assert result["state_of_mind"][0]["valence_classification"] == "unpleasant"
    assert result["state_of_mind"][0]["date"] == "2026-05-05"


def test_parse_skips_metrics_with_no_qty():
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "step_count",
                    "data": [{"date": "2026-04-29 00:00:00 +1000", "source": "iPhone"}],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert result["health_metrics"] == []


def test_parse_metric_avg_fallback():
    """Unsummarised metrics (e.g. heart_rate) use Avg/Min/Max instead of qty."""
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "heart_rate",
                    "units": "bpm",
                    "data": [
                        {
                            "date": "2026-04-29 08:30:00 +1000",
                            "Avg": 72,
                            "Min": 60,
                            "Max": 85,
                            "source": "Apple Watch",
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["health_metrics"]) == 1
    assert result["health_metrics"][0]["metric"] == "heart_rate"
    assert result["health_metrics"][0]["value"] == 72
    assert result["health_metrics"][0]["source"] == "Apple Watch"


def test_parse_metric_avg_preferred_over_qty_for_rates():
    """For rate metrics (heart_rate), Avg wins over qty (qty may be 0 in summarised mode)."""
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "heart_rate",
                    "units": "bpm",
                    "data": [
                        {
                            "date": "2026-04-29 08:30:00 +1000",
                            "qty": 0,
                            "Avg": 72,
                            "Min": 60,
                            "Max": 85,
                            "source": "Apple Watch",
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["health_metrics"]) == 1
    assert result["health_metrics"][0]["value"] == 72


def test_parse_cumulative_metric_uses_qty_over_avg():
    """For cumulative metrics (step_count), qty wins over Avg to avoid overcounting."""
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "step_count",
                    "units": "count",
                    "data": [
                        {
                            "date": "2026-04-29 08:30:00 +1000",
                            "qty": 150,
                            "Avg": 9.554,
                            "source": "Apple Watch",
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["health_metrics"]) == 1
    assert result["health_metrics"][0]["value"] == 150


def test_parse_sleep_unsummarised_phase_records():
    """Unsummarised sleep: data[] entries that ARE phase records with value/qty."""
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "data": [
                        {
                            "date": "2026-04-29 07:00:00 +1000",
                            "value": "HKCategoryValueSleepAnalysis.asleepCore",
                            "qty": 3.2,
                            "startDate": "2026-04-28 23:00:00 +1000",
                            "endDate": "2026-04-29 02:12:00 +1000",
                            "source": "Apple Watch",
                        },
                        {
                            "date": "2026-04-29 07:00:00 +1000",
                            "value": "HKCategoryValueSleepAnalysis.asleepDeep",
                            "qty": 1.5,
                            "startDate": "2026-04-29 02:12:00 +1000",
                            "endDate": "2026-04-29 03:42:00 +1000",
                            "source": "Apple Watch",
                        },
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    phases = {p["phase"]: p for p in result["sleep_phases"]}
    assert phases["core"]["hours"] == 3.2
    assert phases["deep"]["hours"] == 1.5
    assert {p["kind"] for p in phases.values()} == {"segment"}


def test_parse_sleep_unsummarised_no_qty_uses_duration():
    """Unsummarised sleep without qty falls back to calculating hours from start/end."""
    payload = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "data": [
                        {
                            "date": "2026-04-29 07:00:00 +1000",
                            "value": "HKCategoryValueSleepAnalysis.asleepREM",
                            "startDate": "2026-04-29 03:00:00 +1000",
                            "endDate": "2026-04-29 05:00:00 +1000",
                            "source": "Apple Watch",
                        }
                    ],
                }
            ]
        }
    }
    result = parse_health_payload(payload)
    assert len(result["sleep_phases"]) == 1
    assert result["sleep_phases"][0]["phase"] == "rem"
    assert result["sleep_phases"][0]["hours"] == 2.0


@pytest.mark.parametrize("raw,expected", [
    ("Core", "core"), ("HKCategoryValueSleepAnalysis.asleepCore", "core"), ("asleepDeep", "deep"),
    ("HKCategoryValueSleepAnalysis.asleepREM", "rem"), ("REM", "rem"), ("Awake", "awake"),
    ("inBed", "inbed"), ("HKCategoryValueSleepAnalysis.inBed", "inbed"),
    ("asleepUnspecified", "asleep"), ("asleep", "asleep"), ("Mystery", "mystery"),
])
def test_normalise_phase(raw, expected):
    assert normalise_phase(raw) == expected


def _segment(value, start, end):
    return {"date": "2026-12-16 00:00:00 +1100", "value": value, "startDate": start, "endDate": end,
            "source": "Apple Watch"}


def test_two_segments_of_one_stage_are_both_returned():
    payload = {"data": {"metrics": [{"name": "sleep_analysis", "data": [
        _segment("Core", "2026-12-15 23:00:00 +1100", "2026-12-15 23:30:00 +1100"),
        _segment("Core", "2026-12-16 01:00:00 +1100", "2026-12-16 01:20:00 +1100"),
    ]}]}}
    rows = parse_health_payload(payload)["sleep_phases"]
    assert [(r["phase"], r["kind"], r["hours"]) for r in rows] == [
        ("core", "segment", 0.5), ("core", "segment", pytest.approx(1 / 3))]
    assert rows[0]["start_time"] != rows[1]["start_time"]


def test_unknown_stage_is_kept_not_dropped():
    payload = {"data": {"metrics": [{"name": "sleep_analysis", "data": [
        _segment("Mystery", "2026-12-16 01:00:00 +1100", "2026-12-16 02:00:00 +1100")]}]}}
    rows = parse_health_payload(payload)["sleep_phases"]
    assert [(r["phase"], r["hours"]) for r in rows] == [("mystery", 1.0)]

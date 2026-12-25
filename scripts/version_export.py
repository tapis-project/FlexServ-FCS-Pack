"""Write a versioned parser and registry snapshot from an installed engine."""

import inspect
import platform


def snapshot(arguments: dict, models: dict) -> dict:
    return {
        "schema_version": 1,
        "made_on": f"{platform.system()}/{platform.machine()}",
        "arguments": arguments,
        "models": models,
    }


def sglang_classes(registry: dict) -> dict:
    result = {}
    for name, cls in sorted(registry.items()):
        if not inspect.isclass(cls) or not hasattr(cls, "forward"):
            continue
        parameters = inspect.signature(cls.forward).parameters
        result[name] = {
            "pp": "pp_proxy_tensors" in parameters and "MistralLarge4" not in name,
            "lora": bool(getattr(cls, "supported_lora_modules", None)),
            "moe": hasattr(cls, "get_model_config_for_expert_location"),
        }
    return result


def vllm_classes() -> dict:
    from vllm.model_executor.models.registry import ModelRegistry
    from vllm.model_executor.models.interfaces import MixtureOfExperts, supports_pp, supports_lora
    import sys

    result = {}
    for name, entry in sorted(ModelRegistry.models.items()):
        try:
            cls = entry.load_model_cls()
            result[name] = {
                "pp": supports_pp(cls) and "MistralLarge4" not in name,
                "lora": supports_lora(cls),
                "moe": MixtureOfExperts in cls.__mro__,
            }
        except (ImportError, AttributeError, RuntimeError, ValueError, TypeError) as exc:
            print(f"Could not inspect {name} ({type(exc).__name__}).", file=sys.stderr)
    if not result:
        raise ValueError("The model registry could not be inspected.")
    return result

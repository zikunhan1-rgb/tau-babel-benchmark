"""Language-controlled user simulators.

One subclass of tau2's UserSimulator per language condition. The only
modification is appending the language directive block to the global
simulation guidelines — identical hook and template across languages, so the
language is the sole manipulated variable on the simulator side.
"""

from tau2.user.user_simulator import UserSimulator

from taubabel.langs import LANGS, Lang


def make_lang_user_simulator(lang: Lang) -> type[UserSimulator]:
    class LangUserSimulator(UserSimulator):
        TAUBABEL_LANG = lang.code

        @property
        def global_simulation_guidelines(self) -> str:  # type: ignore[override]
            base = super().global_simulation_guidelines
            return f"{base}\n\n{lang.directive}"

    LangUserSimulator.__name__ = f"UserSimulator_{lang.code}"
    LangUserSimulator.__qualname__ = LangUserSimulator.__name__
    return LangUserSimulator


LANG_USER_SIMULATORS: dict[str, type[UserSimulator]] = {
    f"user_simulator_{code}": make_lang_user_simulator(lang)
    for code, lang in LANGS.items()
}

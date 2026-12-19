"""실제 엔진(app/engines/llama_cpp_engine.py) 가운데 모델 없이 확인할 수 있는 부분.

모델을 GPU에 올려서 하는 테스트는 tests/gpu 에 있습니다.
"""

from helpers import make_settings

from app.engines.llama_cpp_engine import LlamaCppEngine


def test_each_reply_gets_a_new_random_seed(tmp_path):
    engine = LlamaCppEngine(make_settings(tmp_path))
    seeds = {engine._pick_seed() for _ in range(20)}
    # 시드를 정해 두지 않으면 답변마다 새로 뽑습니다(서버를 켤 때마다 같은 답이 나오지 않게).
    assert len(seeds) > 15
    assert all(0 <= seed < 2**31 for seed in seeds)


def test_configured_seed_is_used_as_is(tmp_path):
    engine = LlamaCppEngine(make_settings(tmp_path, seed=7))
    assert {engine._pick_seed() for _ in range(5)} == {7}

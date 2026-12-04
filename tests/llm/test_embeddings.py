import numpy as np

from mimicbot.llm.embeddings import top_k


def test_top_k_orders_by_cosine():
    m = np.array([[1, 0], [0, 1], [0.7, 0.7]], dtype=np.float32)
    m /= np.linalg.norm(m, axis=1, keepdims=True)
    assert top_k(np.array([1, 0], dtype=np.float32), m, 2) == [0, 2]


def test_top_k_empty():
    assert top_k(np.ones(3), np.zeros((0, 0), np.float32), 5) == []

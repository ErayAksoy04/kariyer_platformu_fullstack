"""
Oyunlaştırma Kural Motoru & Redis ZSET Liderlik Servisi:
- XP hesaplama ve rozet açma kuralları (1.0/5 altı ilgisiz yanıtlara 0 XP ve rozet yok)
- Redis Sorted Sets (ZADD / ZINCRBY / ZREVRANGE / ZREVRANK) ile O(log N) sıralama
- Kullanıcı profili ve rozet kalıcılığı PostgreSQL users / user_badges tablolarındadır (repository.py).
"""

from typing import Dict, List, Set, Tuple
from app.config import settings

try:
    import redis
except ImportError:
    redis = None


LEADERBOARD_KEY = "leaderboard:global"

BADGE_CATALOG: Dict[str, dict] = {
    "FIRST_CASE": {"code": "FIRST_CASE", "name": "İlk Vaka", "desc": "İlk gerçek iş vakanı tamamla"},
    "RUBRIC_MASTER": {"code": "RUBRIC_MASTER", "name": "Rubrik Ustası", "desc": "0-5 ölçeğinde 4.5+ puan al"},
    "NO_HINT_HERO": {"code": "NO_HINT_HERO", "name": "İpucusuz Çözüm", "desc": "Hiç ipucu açmadan 4.0+ puan al"},
    "SPONSOR_CANDIDATE": {"code": "SPONSOR_CANDIDATE", "name": "Şirket Adayı", "desc": "Sponsorlu vakada 4.0+ puan al"},
    "COMPETITION_FINALIST": {"code": "COMPETITION_FINALIST", "name": "Yarışma Finalisti", "desc": "Haftalık yarışma vakasını çöz"},
}


class GamificationEngine:
    def __init__(self) -> None:
        self._redis_client = None
        if redis is not None:
            try:
                client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=0.5)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None
        self._memory_zset: Dict[str, float] = {}

    def sync_user_xp(self, user_id: str, total_xp: int) -> None:
        """Kullanıcının toplam XP'sini Redis ZSET (veya fallback ZSET) ile senkronize eder."""
        if self._redis_client is not None:
            self._redis_client.zadd(LEADERBOARD_KEY, {user_id: float(total_xp)})
        else:
            self._memory_zset[user_id] = float(total_xp)

    def increment_user_xp(self, user_id: str, xp_delta: int) -> int:
        """Redis ZINCRBY + ZREVRANK ile O(log N) hızında sıralama günceller ve 1-tabanlı sırayı döner."""
        if self._redis_client is not None:
            self._redis_client.zincrby(LEADERBOARD_KEY, xp_delta, user_id)
            rank_zero = self._redis_client.zrevrank(LEADERBOARD_KEY, user_id)
            return (rank_zero + 1) if rank_zero is not None else 1
        self._memory_zset[user_id] = self._memory_zset.get(user_id, 0.0) + float(xp_delta)
        ordered = sorted(self._memory_zset.keys(), key=lambda u: self._memory_zset[u], reverse=True)
        return ordered.index(user_id) + 1

    def get_ranked_user_ids(self, limit: int = 50) -> List[Tuple[str, int]]:
        if self._redis_client is not None:
            raw = self._redis_client.zrevrange(LEADERBOARD_KEY, 0, limit - 1, withscores=True)
            return [(uid, int(score)) for uid, score in raw]
        return [
            (uid, int(score))
            for uid, score in sorted(self._memory_zset.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        ]

    def calculate_xp(self, base_xp: int, score_0_5: float, hints_used: int, is_pro: bool = False) -> int:
        if score_0_5 < 1.0:
            return 0
        penalty = 0 if is_pro else hints_used * 15
        earned = round((score_0_5 / 5.0) * base_xp) - penalty
        return max(40, earned)

    def evaluate_new_badges(
        self,
        existing_badges: Set[str],
        score_0_5: float,
        hints_used: int,
        is_sponsored: bool,
        is_competition: bool,
    ) -> List[str]:
        if score_0_5 < 1.0:
            return []
        rules = [
            ("FIRST_CASE", True),
            ("RUBRIC_MASTER", score_0_5 >= 4.5),
            ("NO_HINT_HERO", hints_used == 0 and score_0_5 >= 4.0),
            ("SPONSOR_CANDIDATE", is_sponsored and score_0_5 >= 4.0),
            ("COMPETITION_FINALIST", is_competition),
        ]
        return [code for code, cond in rules if cond and code not in existing_badges]


gamification_engine = GamificationEngine()

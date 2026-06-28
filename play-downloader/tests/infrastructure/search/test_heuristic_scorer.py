"""Testes da heurística de score (`heuristic_scorer.py`).

Replica os cenários de `playlist_downloader/services/search_resolution.py`
(legado), adaptados às Entities `Track`/`Candidate` desta reescrita
(ver task-013, DA-05 em `agents/plan.md`). Módulo puro — nenhum teste aqui
faz chamada de rede/subprocess.
"""

from __future__ import annotations

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track
from play_downloader.infrastructure.search.heuristic_scorer import (
    MINIMUM_SCORE,
    NEGATIVE_TERMS,
    OFFICIAL_TERMS,
    PREFER_OFFICIAL,
    is_acceptable_match,
    rank_candidates,
    score_candidate,
)


def _track(**overrides: object) -> Track:
    defaults: dict[str, object] = {
        "title": "Africa",
        "artists": ["Toto"],
        "album": "Toto IV",
    }
    defaults.update(overrides)
    return Track(**defaults)  # type: ignore[arg-type]


def _candidate(**overrides: object) -> Candidate:
    defaults: dict[str, object] = {
        "title": "Africa",
        "url": "https://youtube.com/watch?v=FTQbiNvZqaY",
        "channel": "Toto",
        "duration": 295,
    }
    defaults.update(overrides)
    return Candidate(**defaults)  # type: ignore[arg-type]


class TestModuleConstants:
    def test_should_keep_prefer_official_fixed_to_true(self) -> None:
        assert PREFER_OFFICIAL is True

    def test_should_keep_minimum_score_at_forty(self) -> None:
        assert MINIMUM_SCORE == 40

    def test_should_replicate_legacy_negative_terms(self) -> None:
        assert NEGATIVE_TERMS == {
            "analysis",
            "analise",
            "cover",
            "karaoke",
            "instrumental",
            "live",
            "lyrics",
            "reaction",
            "review",
            "remix",
            "slowed",
            "reverb",
            "tribute",
        }

    def test_should_replicate_legacy_official_terms(self) -> None:
        assert OFFICIAL_TERMS == {
            "official",
            "official audio",
            "official video",
            "provided to youtube",
            "topic",
        }


class TestScoreCandidateTitleMatching:
    def test_should_score_exact_title_match_highest(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Africa", channel="Toto")

        scored = score_candidate(track, candidate)

        assert scored.score == 55 + 20  # exact title + artist match (channel)
        assert "exact title match" in scored.reasons

    def test_should_score_strong_title_overlap_lower_than_exact(self) -> None:
        track = _track(title="Bohemian Rhapsody", artists=[], album=None)
        candidate = _candidate(title="Rhapsody Bohemian Remastered Extended", channel="Queen Official")

        scored = score_candidate(track, candidate)

        assert "strong title overlap" in scored.reasons
        assert scored.score < 55

    def test_should_score_partial_title_overlap_lower_than_strong(self) -> None:
        track = _track(title="Don't Stop Me Now Tonight Forever", artists=[], album=None)
        candidate = _candidate(title="Stop Me Now Tonight", channel="")

        scored = score_candidate(track, candidate)

        assert "partial title overlap" in scored.reasons

    def test_should_penalize_unrelated_title_as_mismatch(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Completely Unrelated Video", channel="Random Channel")

        scored = score_candidate(track, candidate)

        assert "title mismatch" in scored.reasons
        assert scored.score < 0


class TestScoreCandidateArtistAndAlbum:
    def test_should_add_bonus_when_artist_present_in_channel(self) -> None:
        track = _track(title="Hello", artists=["Adele"], album=None)
        candidate = _candidate(title="Hello", channel="Adele")

        scored = score_candidate(track, candidate)

        assert "artist match" in scored.reasons

    def test_should_not_add_artist_bonus_when_track_has_no_artists(self) -> None:
        track = _track(title="Hello", artists=[], album=None)
        candidate = _candidate(title="Hello", channel="SomeChannel")

        scored = score_candidate(track, candidate)

        assert "artist match" not in scored.reasons

    def test_should_add_bonus_when_album_present_in_combined_text(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album="Toto IV")
        candidate = _candidate(title="Africa", channel="Toto IV Official Channel")

        scored = score_candidate(track, candidate)

        assert "album match" in scored.reasons

    def test_should_not_add_album_bonus_when_track_has_no_album(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Africa", channel="Toto")

        scored = score_candidate(track, candidate)

        assert "album match" not in scored.reasons


class TestScoreCandidateNegativeAndOfficialTerms:
    def test_should_penalize_proportionally_to_number_of_negative_terms_found(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        single_negative = _candidate(title="Africa Karaoke Version", channel="Toto")
        double_negative = _candidate(title="Africa Karaoke Live Version", channel="Toto")

        scored_single = score_candidate(track, single_negative)
        scored_double = score_candidate(track, double_negative)

        assert scored_single.score > scored_double.score
        assert any(reason.startswith("negative terms:") for reason in scored_single.reasons)
        assert any(reason.startswith("negative terms:") for reason in scored_double.reasons)

    def test_should_not_penalize_when_no_negative_terms_present(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Africa", channel="Toto")

        scored = score_candidate(track, candidate)

        assert not any(reason.startswith("negative terms:") for reason in scored.reasons)

    def test_should_add_official_bonus_when_prefer_official_and_official_term_present(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Africa (Official Video)", channel="Toto")

        scored = score_candidate(track, candidate)

        assert "official signal" in scored.reasons

    def test_should_not_add_official_bonus_when_no_official_term_present(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Africa", channel="Toto")

        scored = score_candidate(track, candidate)

        assert "official signal" not in scored.reasons


class TestScoreCandidateReturnValue:
    def test_should_return_new_candidate_preserving_original_fields(self) -> None:
        candidate = _candidate(title="Africa", url="https://youtube.com/watch?v=abc", channel="Toto", duration=295)
        track = _track(title="Africa")

        scored = score_candidate(track, candidate)

        assert scored is not candidate
        assert scored.title == candidate.title
        assert scored.url == candidate.url
        assert scored.channel == candidate.channel
        assert scored.duration == candidate.duration

    def test_should_not_mutate_original_candidate(self) -> None:
        candidate = _candidate(title="Africa", channel="Toto")
        track = _track(title="Africa")

        score_candidate(track, candidate)

        assert candidate.score == 0.0
        assert candidate.reasons == []


class TestIsAcceptableMatch:
    def test_should_accept_exact_title_match_above_minimum_score(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album="Toto IV")
        candidate = _candidate(title="Africa (Official Audio)", channel="Toto")

        scored = score_candidate(track, candidate)

        assert is_acceptable_match(track, scored) is True

    def test_should_reject_when_title_does_not_match_even_with_high_score(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidate = _candidate(title="Some Unrelated Title", channel="Toto Official")

        scored = score_candidate(track, candidate)

        assert is_acceptable_match(track, scored) is False

    def test_should_reject_when_score_below_minimum_even_with_title_match(self) -> None:
        track = _track(title="Africa Tonight Forever", artists=[], album=None)
        candidate = _candidate(title="Africa", channel="")

        scored = score_candidate(track, candidate)

        assert scored.score < MINIMUM_SCORE
        assert is_acceptable_match(track, scored) is False


class TestRankCandidates:
    def test_should_return_candidates_sorted_descending_by_score(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album="Toto IV")
        exact_match = _candidate(title="Africa", channel="Toto", url="exact")
        weak_match = _candidate(title="Africa Karaoke Cover", channel="RandomChannel", url="weak")
        unrelated = _candidate(title="Totally Different Song", channel="Nobody", url="unrelated")

        ranked = rank_candidates(track, [weak_match, unrelated, exact_match])

        assert [candidate.url for candidate in ranked] == ["exact", "weak", "unrelated"]
        assert ranked[0].score >= ranked[1].score >= ranked[2].score

    def test_should_populate_reasons_for_every_returned_candidate(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        candidates = [_candidate(title="Africa", channel="Toto"), _candidate(title="Unrelated", channel="X")]

        ranked = rank_candidates(track, candidates)

        assert all(candidate.reasons for candidate in ranked)

    def test_should_return_empty_list_when_no_candidates_given(self) -> None:
        track = _track(title="Africa")

        ranked = rank_candidates(track, [])

        assert ranked == []

    def test_should_not_mutate_input_list(self) -> None:
        track = _track(title="Africa", artists=["Toto"], album=None)
        first = _candidate(title="Unrelated", channel="X", url="first")
        second = _candidate(title="Africa", channel="Toto", url="second")
        candidates = [first, second]

        rank_candidates(track, candidates)

        assert candidates == [first, second]
        assert candidates[0].score == 0.0

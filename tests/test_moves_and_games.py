"""Spoken moves and per-call games.

Run with:  pip install pytest && python -m pytest tests

Reported live: with pawns on d3 and e3 (or from the start, with pawns on d2
and e2), "pawn d4" / "pawn to e3" were refused as illegal, and the board then
reset. The model passes the player's words on as SAN with an explicit pawn
letter ("Pd4"), which plain SAN parsing rejects; speech recognition writes
squares as "d four" or "delta 4"; and new_game had no rule against starting
over after a rejected move. Separately, a call that could not name its game
fell back to whichever game was created last, so with two games running one
player's call could move (or new_game could wipe) the other player's board.
"""
import threading

import chess
import pytest

import app

START = chess.Board()
D3E3 = "rnbqkbnr/pppp1ppp/8/4p3/8/3PP3/PPP2PPP/RNBQKBNR w KQkq - 0 3"
TAKE_D4 = "rnbqkb1r/pppppppp/8/8/3n4/2PPP3/PP3PPP/RNBQKBNR w KQkq - 1 4"   # c3/e3 can both take


@pytest.mark.parametrize("said", [
    "pawn to e3", "Pe3", "pe3", "P-e3", "pawn to e three", "pawn e three", "e three",
    "pawn to echo three", "the e pawn to e3", "e2e3",
])
def test_pawn_to_e3_from_the_start(said):
    move, alts = app.parse_move(START, said)
    assert move is not None and START.san(move) == "e3", (said, alts)


@pytest.mark.parametrize("said", [
    "pawn d4", "Pd4", "pd4", "P d4", "Pd3d4", "pawn to d four", "pawn dee four",
    "pawn to delta 4", "pawn d for", "d four", "the d pawn to d4", "a pawn to d4",
])
def test_pawn_to_d4_with_a_neighbour_on_e3(said):
    board = chess.Board(D3E3)
    move, alts = app.parse_move(board, said)
    assert move is not None and board.san(move) == "d4", (said, alts)


@pytest.mark.parametrize("said,expected", [
    ("c takes d4", "cxd4"), ("the e pawn takes d4", "exd4"), ("pawn e3 takes d4", "exd4"),
])
def test_naming_the_pawn_picks_the_capture(said, expected):
    board = chess.Board(TAKE_D4)
    move, _ = app.parse_move(board, said)
    assert move is not None and board.san(move) == expected


@pytest.mark.parametrize("said", ["pawn takes d4", "Pxd4"])
def test_two_pawns_that_can_take_is_a_question_not_a_guess(said):
    board = chess.Board(TAKE_D4)
    move, alts = app.parse_move(board, said)
    assert move is None and {board.san(m) for m in alts} == {"cxd4", "exd4"}


def test_an_understood_illegal_move_says_what_the_piece_can_do():
    board = chess.Board(D3E3)
    assert app.explain_illegal(board, "pawn e3 to d4") == "The pawn on e3 can move to e4."
    assert "knights that can move are on b1, g1" in app.explain_illegal(board, "knight to d4")


def test_lone_letter_words_stay_words():
    assert app.fold_spoken_squares(" be a good pawn ") == " be a good pawn "
    assert app.fold_spoken_squares(" knight to foxtrot 3 ") == " knight to f3 "


def test_a_rejected_move_never_invites_a_new_game():
    import inspect
    src = inspect.getsource(app)
    assert "Never after a move was illegal" in src
    assert "Do not start a new game." in src and "do not start a new game." in src


# -- one game per call --------------------------------------------------------

def test_a_call_keeps_its_own_game_without_the_game_id():
    a, _ = app.create_game()
    b, _ = app.create_game()      # created later: the old fallback would hand out b
    assert app.resolve_game_id({"call_id": "call-a", "global_data": {"game_id": a}}) == a
    assert app.resolve_game_id({"call_id": "call-a"}) == a
    assert app.resolve_game_id({"call_id": "call-b", "global_data": {"game_id": b}}) == b
    assert app.resolve_game_id({"call_id": "call-a"}) == a


def test_a_call_with_no_game_never_gets_someone_elses():
    app.create_game()
    assert app.resolve_game_id({"call_id": "stranger"}) is None
    assert app.resolve_game_id({}) is None


def test_two_games_at_once_stay_apart():
    """Two calls on two threads, each looking up its game without the
    game_id over and over, while the other keeps creating games."""
    a, _ = app.create_game()
    b, _ = app.create_game()
    app.resolve_game_id({"call_id": "t-a", "global_data": {"game_id": a}})
    app.resolve_game_id({"call_id": "t-b", "global_data": {"game_id": b}})
    wrong = []

    def player(call_id, mine):
        for _ in range(300):
            app.create_game()     # someone else starts a game meanwhile
            got = app.resolve_game_id({"call_id": call_id})
            if got != mine:
                wrong.append((call_id, got))

    threads = [threading.Thread(target=player, args=("t-a", a)),
               threading.Thread(target=player, args=("t-b", b))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not wrong


def test_call_bindings_are_bounded():
    for i in range(app.CALL_GAMES_CAP + 50):
        app.bind_call(f"c{i}", "g")
    assert len(app.CALL_GAMES) <= app.CALL_GAMES_CAP

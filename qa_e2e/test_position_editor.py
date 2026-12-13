from playwright.sync_api import expect

def test_EDIT_invalid_and_valid(trainer):
    t = trainer
    t.drawer()
    t.loc('mode').select_option('game')
    t.btn('♟ Редактор позиції на дошці').click()
    t.drawer(False)
    expect(t.loc('positionEditor')).to_be_visible()
    t.btn('Очистити дошку').click()
    expect(t.loc('board').locator('.occupied')).to_have_count(0)
    t.response('/api/position/validate$', lambda: t.btn('✓ Застосувати й почати партію').click(), 'POST', 422)
    expect(t.loc('positionEditor')).to_be_visible()
    t.btn('Початкова позиція').click()
    expect(t.loc('board').locator('.occupied')).to_have_count(32)
    t.response('/api/games$', lambda: t.btn('✓ Застосувати й почати партію').click(), 'POST')
    expect(t.loc('positionEditor')).to_be_hidden()

def test_EDIT_place_remove_move_and_fen(trainer):
    import chess
    t = trainer
    t.drawer()
    t.loc('mode').select_option('game')
    t.btn('♟ Редактор позиції на дошці').click()
    t.drawer(False)
    t.btn('Очистити дошку').click()
    t.loc('editorPalette').get_by_role('button', name='Біла K', exact=True).click()
    t.square('e1').click()
    t.loc('editorPalette').get_by_role('button', name='Чорна K', exact=True).click()
    t.square('e8').click()
    t.loc('editorPalette').get_by_role('button', name='Біла R', exact=True).click()
    t.square('a1').click()
    t.loc('editorMove').click()
    t.square('a1').click()
    t.square('a2').click()
    t.loc('editorTurn').select_option('b')
    b = chess.Board(t.loc('editorFen').input_value())
    assert b.turn == chess.BLACK and b.piece_at(chess.A2) == chess.Piece(chess.ROOK, chess.WHITE) and (b.piece_at(chess.A1) is None)
    t.loc('editorErase').click()
    t.square('a2').click()
    assert chess.Board(t.loc('editorFen').input_value()).piece_at(chess.A2) is None
    fen = '4k3/8/8/8/8/8/4P3/4K3 w - - 0 1'
    t.loc('editorFen').fill(fen)
    expect(t.square('e2').locator('.piece')).to_have_count(1)
    assert chess.Board(t.loc('editorFen').input_value()).fen() == fen

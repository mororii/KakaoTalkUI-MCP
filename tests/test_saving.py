"""Saving from a room: tidying what the worker saved, the day's photo list, and what the save tools report."""
import csv
import struct
from unittest.mock import Mock

import pytest

from kakao_mcp import delivery, saving, server


def incoming(folder, name, *contents):
    """Files the worker left in one of its incoming folders."""
    box = folder / f'.incoming-{name}'
    box.mkdir(parents=True)
    paths = []
    for index, content in enumerate(contents):
        path = box / f'KakaoTalk_{index}.jpg'
        path.write_bytes(content)
        paths.append(str(path))
    return paths


def post(files, time='오후 4:50', sender='홍길동', kind='bundle', **more):
    return {'kind': kind, 'date': '2026-12-02', 'time': time, 'sender': sender, 'count': len(files),
            'files': files, 'status': 'saved', **more}


def test_flat_layout_names_files_by_day_time_and_sender(tmp_path):
    rows, paths, duplicates = saving.collect([post(incoming(tmp_path, 'a', b'1', b'2'))], tmp_path)
    assert [row['files'] for row in rows] == [['20261202_1650_홍길동_01.jpg', '20261202_1650_홍길동_02.jpg']]
    assert rows[0]['photo_count'] == 2 and duplicates == 0 and len(paths) == 2
    assert not list(tmp_path.glob('.incoming-*'))


def test_folders_layout_groups_one_senders_posts_made_within_minutes(tmp_path):
    posts = [post(incoming(tmp_path, 'a', b'1'), '오전 7:41'), post(incoming(tmp_path, 'b', b'2'), '오전 7:42'),
             post(incoming(tmp_path, 'c', b'3'), '오전 7:49', '김철수'), post(incoming(tmp_path, 'd', b'4'), '오후 4:50')]
    rows, _, _ = saving.collect(posts, tmp_path, layout='folders')
    folders = [row['files'][0].replace('\\', '/').rsplit('/', 1)[0] for row in rows]
    assert folders == ['2026-12-02/0741_홍길동', '2026-12-02/0741_홍길동', '2026-12-02/0749_김철수',
                       '2026-12-02/1650_홍길동']
    assert rows[1]['files'][0].endswith('20261202_0742_홍길동_01.jpg')


def test_a_message_saved_twice_is_kept_once_but_a_photo_posted_twice_stays_in_both(tmp_path):
    posts = [post(incoming(tmp_path, 'a', b'same', b'x')), post(incoming(tmp_path, 'b', b'same', b'x')),
             post(incoming(tmp_path, 'c', b'same'), '오후 8:44')]
    rows, paths, duplicates = saving.collect(posts, tmp_path)
    assert duplicates == 2 and len(paths) == 3 and len(rows) == 2
    assert not list(tmp_path.glob('.incoming-*'))


def test_rows_are_ordered_by_time_and_keep_what_went_wrong(tmp_path):
    failed = {'kind': 'bundle', 'date': '2026-12-02', 'time': '오전 8:02', 'sender': 'A', 'count': 5, 'files': [],
              'status': 'failed', 'error': 'The photo save menu did not open'}
    rows, paths, _ = saving.collect([post(incoming(tmp_path, 'a', b'1')), failed], tmp_path)
    assert [row['time'] for row in rows] == ['오전 8:02', '오후 4:50']
    assert rows[0]['status'] == 'failed' and rows[0]['photo_count'] == 5 and rows[0]['files'] == []
    assert len(paths) == 1


def test_files_keep_their_own_names_and_unsafe_sender_names_are_cleaned(tmp_path):
    box = tmp_path / '.incoming-f'
    box.mkdir()
    (box / '도면 v2.dwg').write_bytes(b'd')
    (tmp_path / '도면 v2.dwg').write_bytes(b'older')
    rows, _, _ = saving.collect([post([str(box / '도면 v2.dwg')], kind='file')], tmp_path, keep_names=True)
    assert rows[0]['files'] == ['도면 v2 (2).dwg'] and 'photo_count' not in rows[0]
    assert saving.safe_name('a/b:c*?.') == 'a_b_c__' and saving.safe_name('') == 'unknown'


def test_day_words_and_formats():
    assert saving.day('2026.12.02') == saving.day('2026/12/02') == '2026-12-02'
    assert saving.day('today') == saving.date.today().isoformat() and saving.day('') is None
    with pytest.raises(ValueError):
        saving.day('2일 전')


def test_transcript_has_a_line_per_message_under_its_day():
    text = saving.transcript('방', [
        {'date': '2026년 12월 2일 수요일', 'time': '오전 7:41', 'sender': 'A', 'text': '첫 줄\n둘째 줄'},
        {'date': '2026년 12월 2일 수요일', 'time': '오전 7:42', 'sender': None, 'outgoing': True, 'text': '네'},
        {'date': '2026년 12월 3일 목요일', 'time': '오전 9:00', 'sender': 'B', 'text': '사진 3장'}])
    lines = text.splitlines()
    assert lines[0].startswith('방 (3 messages')
    assert lines.count('--- 2026년 12월 2일 수요일 ---') == 1 and '--- 2026년 12월 3일 목요일 ---' in lines
    assert '[오전 7:41] A: 첫 줄' in lines and '    둘째 줄' in lines and '[오전 7:42] 나: 네' in lines


def jpeg_taken_at(stamp):
    """The smallest JPEG that says when it was taken."""
    value = stamp.encode() + b'\x00'
    exif = struct.pack('<HHHII', 1, 0x9003, 2, len(value), 44) + struct.pack('<I', 0) + value
    first = struct.pack('<HHHII', 1, 0x8769, 4, 1, 26) + struct.pack('<I', 0)
    tiff = b'II*\x00' + struct.pack('<I', 8) + first + exif
    body = b'Exif\x00\x00' + tiff
    return b'\xff\xd8\xff\xe1' + struct.pack('>H', len(body) + 2) + body + b'\xff\xd9'


def test_capture_time_comes_from_the_photo_itself(tmp_path):
    photo = tmp_path / 'a.jpg'
    photo.write_bytes(jpeg_taken_at('2026:12:02 07:35:10'))
    plain = tmp_path / 'b.jpg'
    plain.write_bytes(b'\xff\xd8\xff\xd9')
    broken = tmp_path / 'c.jpg'
    broken.write_bytes(b'\xff\xd8\xff\xe1\x00\x10Exif\x00\x00XX')
    assert saving.taken(photo) == '2026-12-02 07:35:10'
    assert saving.taken(plain) == '' and saving.taken(broken) == '' and saving.taken(tmp_path / 'none.jpg') == ''


def test_day_index_lists_every_photo_on_disk_and_points_at_the_first_copy(tmp_path):
    posts = [post(incoming(tmp_path, 'a', jpeg_taken_at('2026:12:02 07:35:10'), b'two'), '오전 7:41'),
             post(incoming(tmp_path, 'b', b'two'), '오후 8:44', '김 철수')]
    saving.collect(posts, tmp_path, layout='folders')
    listing, gallery = saving.write_index(tmp_path / '2026-12-02')
    with open(listing, encoding='utf-8-sig', newline='') as handle:
        table = list(csv.reader(handle))
    assert table[0][:3] == ['게시일', '게시시각', '보낸이'] and len(table) == 4
    assert table[1][:5] == ['2026-12-02', '07:41', '홍길동', '0741_홍길동', '20261202_0741_홍길동_01.jpg']
    assert table[1][6] == '2026-12-02 07:35:10' and table[2][6] == ''
    assert table[3][1:4] == ['20:44', '김 철수', '2044_김 철수']
    assert table[3][7] == '0741_홍길동/20261202_0741_홍길동_02.jpg' and table[2][7] == ''
    page = gallery.read_text(encoding='utf-8')
    assert page.count('<img ') == 3 and '2026-12-02 · 3장' in page and '2044_%EA%B9%80%20%EC%B2%A0%EC%88%98/' in page


@pytest.fixture
def room(monkeypatch, tmp_path):
    """A Qt KakaoTalk whose save walk returns what the test puts in room.data."""
    qt = Mock()
    qt.data = {'posts': [], 'complete': True, 'handled': 0, 'elapsed_ms': 1200}
    qt.save_media.side_effect = lambda *args, **kwargs: qt.data
    monkeypatch.setattr(server, '_qt', lambda: qt)
    monkeypatch.setattr(delivery, 'resolve', Mock())
    qt.folder = tmp_path
    return qt


def test_a_day_of_photos_is_saved_into_folders_with_its_index(room):
    room.data['posts'] = [post(incoming(room.folder, 'a', b'1', b'2'), '오전 7:41')]
    result = server.kakao_download_images('방', str(room.folder), date='2026-12-02', layout='folders')
    assert result['complete'] and result['date'] == '2026-12-02' and len(result['images']) == 2
    assert result['posts'][0]['photo_count'] == 2 and 'next_skip_posts' not in result and 'error' not in result
    assert [name.rsplit('\\', 1)[-1] for name in result['index_files']] == ['사진목록.csv', '사진모음.html']
    kwargs = room.save_media.call_args.kwargs
    assert kwargs['date'] == '2026-12-02' and kwargs['limit'] == 0 and kwargs['budget_sec'] == 90


def test_a_long_day_says_where_the_next_call_goes_on(room):
    room.data.update(posts=[post(incoming(room.folder, 'a', b'1'))], complete=False, handled=3, stopped='time_budget')
    result = server.kakao_download_images('방', str(room.folder), date='2026-12-02', skip_posts=6, time_limit_sec=5)
    assert result['complete'] is False and result['next_skip_posts'] == 9 and result['stopped'] == 'time_budget'
    assert room.save_media.call_args.kwargs['skip'] == 6 and room.save_media.call_args.kwargs['budget_sec'] == 20


def test_a_jump_while_scrolling_is_never_reported_as_a_complete_day(room):
    room.data.update(posts=[post(incoming(room.folder, 'a', b'1'))], unmatched_scrolls=1)
    result = server.kakao_download_images('방', str(room.folder), date='2026-12-02')
    assert result['complete'] is False and 'jumped' in result['warning']


def test_photo_problems_are_an_error_only_when_nothing_was_saved(room):
    failed = {'kind': 'bundle', 'date': '2026-12-02', 'time': '오전 8:02', 'sender': 'A', 'count': 5, 'files': [],
              'status': 'failed', 'error': 'The photo save menu did not open'}
    video = {'kind': 'video', 'date': '2026-12-02', 'time': '오전 8:03', 'sender': 'A', 'files': [],
             'status': 'video_skipped'}
    room.data['posts'] = [failed, video]
    result = server.kakao_download_images('방', str(room.folder))
    assert result['error'] == 'The photo save menu did not open' and result['videos_not_saved'] == 1
    assert room.save_media.call_args.kwargs['limit'] == 10
    room.data['posts'] = [failed, post(incoming(room.folder, 'a', b'1'))]
    result = server.kakao_download_images('방', str(room.folder))
    assert 'error' not in result and result['warning'].startswith('1 message')


def test_files_are_saved_copied_from_kakaotalks_folder_or_explained(room, monkeypatch, tmp_path):
    received = tmp_path / 'received'
    received.mkdir()
    (received / 'old.pdf').write_bytes(b'pdf')
    monkeypatch.setattr(saving, 'received_file', lambda name: received / name if name == 'old.pdf' else None)
    box = room.folder / '.incoming-f'
    box.mkdir()
    (box / 'new.zip').write_bytes(b'zip')
    base = {'kind': 'file', 'date': '2026-12-02', 'time': '오후 1:00', 'files': []}
    room.data['posts'] = [
        {**base, 'sender': 'A', 'file_name': 'new.zip', 'files': [str(box / 'new.zip')], 'status': 'saved'},
        {**base, 'sender': 'A', 'file_name': 'old.pdf', 'status': 'already_downloaded'},
        {**base, 'sender': 'A', 'file_name': 'gone.hwp', 'status': 'already_downloaded'},
        {**base, 'outgoing': True, 'file_name': 'mine.xlsx', 'status': 'already_downloaded'},
        {**base, 'sender': 'A', 'file_name': 'expired.dwg', 'status': 'not_available'}]
    result = server.kakao_download_files('방', str(room.folder))
    assert [entry['status'] for entry in result['files']] == [
        'saved', 'saved', 'already_downloaded', 'sent_from_this_pc', 'not_available']
    assert result['files'][1]['copied_from'].endswith('old.pdf') and len(result['paths']) == 2
    assert (room.folder / 'new.zip').read_bytes() == b'zip' and (room.folder / 'old.pdf').read_bytes() == b'pdf'
    assert 'error' not in result and result['message'].startswith('Saved 2 of 5 file(s)')
    assert room.save_media.call_args.kwargs['row_limit'] == 5 and room.save_media.call_args.args[2] == ('file',)


def test_save_tools_refuse_bad_arguments_before_touching_kakaotalk(room):
    assert server.kakao_download_images('방', max_images=0)['code'] == 'invalid_argument'
    assert server.kakao_download_files('방', skip_posts=-1)['code'] == 'invalid_argument'
    with pytest.raises(delivery.DeliveryError) as refused:
        server.kakao_download_images('방', str(room.folder), date='그저께')
    assert refused.value.code == 'invalid_argument'
    room.save_media.assert_not_called()


def test_messages_are_saved_as_a_text_file(monkeypatch, tmp_path):
    messages = [{'date': '2026년 12월 2일 수요일', 'time': '오전 7:41', 'sender': 'A', 'text': '안녕',
                 'timestamp': '2026-12-02T07:41:00'}]
    monkeypatch.setattr(server, '_messages', Mock(return_value=({'read_method': 'uia'}, messages)))
    result = server.kakao_save_messages('방/1', str(tmp_path), date='2026-12-02')
    assert result['count'] == 1 and result['first'] == '2026-12-02T07:41:00'
    assert result['path'].endswith('방_1_2026-12-02.txt')
    assert '[오전 7:41] A: 안녕' in (tmp_path / '방_1_2026-12-02.txt').read_text(encoding='utf-8-sig')
    assert server._messages.call_args.args[1] is None
    server.kakao_save_messages('방', str(tmp_path))
    assert server._messages.call_args.args[1] == 100


def test_member_list_says_when_it_is_shorter_than_the_room_header(monkeypatch):
    monkeypatch.setattr(delivery, 'resolve', Mock())
    listed = {'participants': [{'name': '나', 'role': '나'}, {'name': 'A'}], 'expected': 15}
    monkeypatch.setattr(server.controller, 'list_participants', Mock(return_value=listed))
    result = server.kakao_list_participants('방')
    assert result['count'] == 2 and result['partial'] is True and result['member_count'] == 15
    listed['expected'] = 2
    assert 'partial' not in server.kakao_list_participants('방')

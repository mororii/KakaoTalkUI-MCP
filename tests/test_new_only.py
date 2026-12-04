"""Saving only the photos that came since the last call (new_only)."""
from unittest.mock import Mock

import pytest

from kakao_mcp import delivery, saving, server

DAY = '2026-12-02'


def photos(folder, name, *contents):
    box = folder / f'.incoming-{name}'
    box.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, content in enumerate(contents):
        path = box / f'KakaoTalk_{index}.jpg'
        path.write_bytes(content)
        paths.append(str(path))
    return paths


def post(files, time, date=DAY, status='saved', **more):
    return {'kind': 'bundle', 'date': date, 'time': time, 'sender': '홍길동', 'count': len(files) or 1,
            'files': files, 'status': status, **more}


def mark(time, count=1):
    return {'kind': 'bundle', 'time': time, 'count': count}


@pytest.fixture
def room(monkeypatch, tmp_path):
    """A Qt KakaoTalk whose save walk answers with what the test queued, one answer for each walk."""
    qt = Mock()
    qt.answers = []
    qt.save_media.side_effect = lambda *args, **kwargs: {'complete': True, 'elapsed_ms': 1000,
                                                         'skipped': kwargs['skip'], **qt.answers.pop(0)}
    monkeypatch.setattr(server, '_qt', lambda: qt)
    monkeypatch.setattr(delivery, 'resolve', Mock())
    monkeypatch.setattr(saving, 'today', lambda: DAY)
    qt.folder = tmp_path
    return qt


def new(room, **arguments):
    return server.kakao_download_images('방', str(room.folder), new_only=True, **arguments)


def walks(room):
    return [(call.kwargs['date'], call.kwargs['skip']) for call in room.save_media.call_args_list]


def test_the_first_call_saves_the_day_and_the_next_only_what_came_after(room):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41'),
                               post(photos(room.folder, 'b', b'2', b'3'), '오전 7:42')]},
                    {'posts': [post(photos(room.folder, 'c', b'4'), '오전 9:00')], 'skipped_last': mark('오전 7:42', 2)},
                    {'posts': [], 'skipped_last': mark('오전 9:00')}]
    first, second, third = new(room, date=DAY), new(room, date=DAY), new(room, date=DAY)
    assert walks(room) == [(DAY, 0), (DAY, 2), (DAY, 3)]
    assert [len(result['images']) for result in (first, second, third)] == [3, 1, 0]
    assert second['new_only'] is True and second['complete'] is True and 'error' not in third
    assert second['days'] == [{'date': DAY, 'new_messages': 1, 'new_photos': 1, 'complete': True}]
    assert len(list(room.folder.glob('*.jpg'))) == 4


def test_a_message_that_could_not_be_saved_is_tried_again_without_doubling_the_others(room):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41'),
                               post([], '오전 7:42', status='failed', error='The photo save menu did not open'),
                               post(photos(room.folder, 'c', b'3'), '오전 7:43')]},
                    {'posts': [post(photos(room.folder, 'b', b'2'), '오전 7:42'),
                               post(photos(room.folder, 'c2', b'3'), '오전 7:43')],
                     'skipped_last': mark('오전 7:41')}]
    first, second = new(room, date=DAY), new(room, date=DAY)
    assert walks(room) == [(DAY, 0), (DAY, 1)]
    assert len(first['images']) == 2 and 'warning' in first
    assert len(second['images']) == 1 and second['duplicates_removed'] == 1
    assert len(list(room.folder.glob('*.jpg'))) == 3


def test_the_day_is_walked_again_when_the_messages_before_are_not_the_ones_saved_last_time(room):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41'),
                               post(photos(room.folder, 'b', b'2'), '오전 7:42')]},
                    # 7:41 was deleted and 9:00 came: the two messages passed over end with the new one.
                    {'posts': [], 'skipped_last': mark('오전 9:00')},
                    {'posts': [post(photos(room.folder, 'b2', b'2'), '오전 7:42'),
                               post(photos(room.folder, 'c', b'4'), '오전 9:00')]}]
    new(room, date=DAY)
    second = new(room, date=DAY)
    assert walks(room) == [(DAY, 0), (DAY, 2), (DAY, 0)]
    assert len(second['images']) == 1 and second['images'][0].endswith('0900_홍길동_01.jpg')
    assert 'walked again' in second['note']
    room.answers = [{'posts': [], 'skipped_last': mark('오전 9:00')}]
    assert new(room, date=DAY)['images'] == [] and walks(room)[-1] == (DAY, 2)


def test_fewer_messages_than_were_saved_also_means_walking_the_day_again(room):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41'),
                               post(photos(room.folder, 'b', b'2'), '오전 7:42')]},
                    {'posts': [], 'skipped': 1, 'skipped_last': mark('오전 7:41')},
                    {'posts': [post(photos(room.folder, 'a2', b'1'), '오전 7:41')]}]
    new(room, date=DAY)
    second = new(room, date=DAY)
    assert walks(room)[-1] == (DAY, 0) and second['images'] == [] and second['duplicates_removed'] == 1


def test_without_a_date_it_goes_on_from_the_last_day_to_today(room, monkeypatch):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41')]}]
    assert new(room)['days'][0]['date'] == DAY
    monkeypatch.setattr(saving, 'today', lambda: '2026-12-04')
    room.answers = [{'posts': [post(photos(room.folder, 'b', b'2'), '오후 9:00')], 'skipped_last': mark('오전 7:41')},
                    {'posts': []},
                    {'posts': [post(photos(room.folder, 'c', b'3'), '오전 8:00', date='2026-12-04')]}]
    result = new(room, layout='folders')
    assert walks(room)[1:] == [(DAY, 1), ('2026-12-03', 0), ('2026-12-04', 0)]
    assert [(day['date'], day['new_photos']) for day in result['days']] == [(DAY, 1), ('2026-12-03', 0),
                                                                           ('2026-12-04', 1)]
    assert result['complete'] is True and len(result['images']) == 2 and len(result['index_files']) == 4
    # The days before today are finished; only today is looked at the next time.
    room.answers = [{'posts': [], 'skipped_last': mark('오전 8:00')}]
    new(room)
    assert walks(room)[4:] == [('2026-12-04', 1)]


def test_it_stops_between_days_when_the_time_is_used_up_and_goes_on_the_next_time(room, monkeypatch):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41')]}]
    new(room)
    monkeypatch.setattr(saving, 'today', lambda: '2026-12-04')
    room.answers = [{'posts': [], 'skipped_last': mark('오전 7:41'), 'elapsed_ms': 25000}]
    result = new(room, time_limit_sec=40)
    assert result['complete'] is False and result['days_left'] == ['2026-12-03', '2026-12-04']
    room.answers = [{'posts': []}, {'posts': []}]
    assert new(room)['complete'] is True and walks(room)[2:] == [('2026-12-03', 0), ('2026-12-04', 0)]


def test_a_day_cut_short_is_not_finished(room, monkeypatch):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41')], 'complete': False,
                     'stopped': 'time_budget'}]
    first = new(room)
    assert first['complete'] is False and first['stopped'] == 'time_budget'
    monkeypatch.setattr(saving, 'today', lambda: '2026-12-03')
    room.answers = [{'posts': [], 'skipped_last': mark('오전 7:41')}, {'posts': []}]
    new(room)
    assert walks(room)[1:] == [(DAY, 1), ('2026-12-03', 0)]


def test_each_room_and_folder_keeps_its_own_place(room, tmp_path):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41')]}, {'posts': []}, {'posts': []}]
    new(room, date=DAY)
    server.kakao_download_images('다른 방', str(room.folder), new_only=True, date=DAY)
    server.kakao_download_images('방', str(tmp_path / 'other'), new_only=True, date=DAY)
    assert [skip for _, skip in walks(room)] == [0, 0, 0]


def test_new_only_refuses_skip_posts_and_leaves_ordinary_saving_alone(room):
    assert new(room, skip_posts=2)['code'] == 'invalid_argument'
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1'), '오전 7:41')]}]
    plain = server.kakao_download_images('방', str(room.folder), date=DAY)
    assert 'new_only' not in plain and not (room.folder / saving.PROGRESS_NAME).exists()


def test_photos_of_a_minute_saved_by_a_later_call_are_numbered_on(room):
    room.answers = [{'posts': [post(photos(room.folder, 'a', b'1', b'2'), '오전 7:41')]},
                    {'posts': [post(photos(room.folder, 'b', b'3'), '오전 7:41')], 'skipped_last': mark('오전 7:41', 2)}]
    new(room, date=DAY)
    second = new(room, date=DAY)
    assert second['images'][0].endswith('20261202_0741_홍길동_03.jpg')
    assert sorted(path.name[-6:] for path in room.folder.glob('*.jpg')) == ['01.jpg', '02.jpg', '03.jpg']

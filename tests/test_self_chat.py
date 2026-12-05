"""The chat with yourself by the words the user says for it, and what an AI tool is told before it starts."""
import asyncio

import pytest

from kakao_mcp import server


@pytest.fixture
def me(monkeypatch):
    """KakaoTalk whose friend list starts with the user's own profile. What was asked of it is the list returned."""
    asked = []

    class Qt:
        @staticmethod
        def list_friends(limit=None):
            asked.append(('friends', limit))
            return {'friends': [{'kind': 'ContactMeDelegate', 'name': '김아무, 오늘의 한마디', 'section': None},
                                {'kind': 'ContactFriendDelegate', 'name': '이친구', 'section': '친구'}]}

        @staticmethod
        def search(query):
            asked.append(('search', query))
            return {'results': [{'name': f'나와의 채팅, {query}, 글, 오후 1:02', 'kind': 'ChatRoomItemDelegate', 'section': None}]}

    monkeypatch.setattr(server, '_qt', lambda: Qt)
    monkeypatch.setattr(server, '_ME', {}, raising=False)
    return asked


def test_the_chat_with_yourself_is_named_as_the_user_says_it(me, monkeypatch):
    # Its title in KakaoTalk is the user's own name, and KakaoTalk's search finds nothing for "나와의 채팅".
    # Two AI tools each spent three or four calls (about twenty seconds) finding the room.
    sent = []
    monkeypatch.setattr(server.delivery, 'deliver', lambda kind, entries, **more: sent.append(list(entries)) or {'success': True})
    send = server.TOOLS['kakao_send_message']
    send('나와의 채팅', '글')
    send(room_name='나와의 대화', message='글')
    send(' my chatroom ', '글')
    send('이친구', '글')                                      # any other name is the room's title, as before
    assert sent == [[('김아무', '글')], [('김아무', '글')], [('김아무', '글')], [('이친구', '글')]]
    assert me == [('friends', 1)]                             # the name is looked up once
    server.TOOLS['kakao_send_bulk'](['나와의 채팅', '이친구'], '글')
    assert sent[-1] == [('김아무', '글'), ('이친구', '글')]


def test_searching_for_those_words_finds_the_chat_with_yourself(me):
    found = server.TOOLS['kakao_search']('나와의 채팅')
    assert ('search', '김아무') in me
    assert found['results'][0]['title'] == '김아무' and found['results'][0]['kind'] == '나와의 채팅'


def test_a_tool_that_waits_takes_the_words_too(me, monkeypatch):
    asked = []
    monitor = type('Monitor', (), {'get_events': lambda self, *arguments: asked.append(arguments) or [],
                                   'status': lambda self, *arguments: {'monitoring': False}, 'is_running': False})()
    monkeypatch.setattr(server.controller, '_chat_monitor', monitor)
    answer = asyncio.run(server.TOOLS['kakao_get_monitor_events'](room_name='나와의 채팅'))
    assert asked == [(0, '김아무')] and answer['event_count'] == 0


def test_without_the_users_own_profile_the_answer_says_what_to_pass(me, monkeypatch):
    monkeypatch.setattr(server._qt(), 'list_friends', staticmethod(lambda limit=None: {'friends': [{'kind': 'ContactFriendDelegate', 'name': '이친구'}]}))
    with pytest.raises(server.delivery.DeliveryError) as told:
        server.TOOLS['kakao_read_messages']('나와의 채팅')
    assert told.value.code == 'room_not_found' and 'own name' in str(told.value)


def test_what_an_ai_tool_is_told_before_it_starts():
    said = server.app.instructions or ''
    assert '나와의 채팅' in said                               # the chat with yourself
    assert 'Workspace' in said and 'kakao_workspace' in said and '카카오톡 Workspace' in said
    assert 'restart' in said and 'never end' in said.lower()    # an AI tool ended KakaoTalk with Stop-Process
    told = server.kakao_workspace.__doc__ or ''
    for words in ('"view"', '"show"', '"hide"', '"status"', '카카오톡 Workspace', 'restart', 'lock'):
        assert words in told, words
    assert 'nobody sees' not in told                            # it read that and said the user cannot watch
    assert 'never' in told.lower() and 'Stop-Process' in told
    assert '나와의 채팅' in (server.kakao_search.__doc__ or '')

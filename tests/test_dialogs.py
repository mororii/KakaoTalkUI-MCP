"""Questions and messages for a person."""
import ctypes

from kakao_mcp import dialogs


def test_the_first_paragraph_is_the_heading():
    assert dialogs.parts('카카오톡을 옮기지 못했습니다.\n\n까닭\n\n둘째 문단') == ('카카오톡을 옮기지 못했습니다.', '까닭\n\n둘째 문단')
    assert dialogs.parts('한 문단') == ('한 문단', '')


def test_the_structures_are_the_size_windows_expects():
    # commctrl.h packs them to one byte; a wrong size makes TaskDialogIndirect fail with E_INVALIDARG.
    assert ctypes.sizeof(dialogs.Config) == 160 and ctypes.sizeof(dialogs.Button) == 12


def test_without_the_new_dialog_the_old_message_box_is_used(monkeypatch):
    asked = []

    def missing(*arguments, **options):
        raise OSError('no TaskDialogIndirect')

    monkeypatch.setattr(dialogs, '_task', missing)
    monkeypatch.setattr(dialogs, '_box', lambda text, flags: asked.append((text, flags)) or 6)
    assert dialogs.ask('옮길까요?', '글이 사라집니다.', yes='옮기기', no='그대로 두기') is True
    assert '옮길까요?' in asked[0][0] and '글이 사라집니다.' in asked[0][0]
    dialogs.tell('못 옮겼습니다.', '까닭')
    assert len(asked) == 2


def test_the_question_is_answered_no_unless_the_first_button_was_pressed(monkeypatch):
    monkeypatch.setattr(dialogs, '_task', lambda *arguments, **options: None)       # closed with Esc or the X
    assert dialogs.ask('옮길까요?', '', yes='옮기기', no='그대로 두기') is False
    monkeypatch.setattr(dialogs, '_task', lambda *arguments, **options: 1)
    assert dialogs.ask('옮길까요?', '', yes='옮기기', no='그대로 두기') is False
    monkeypatch.setattr(dialogs, '_task', lambda *arguments, **options: 0)
    assert dialogs.ask('옮길까요?', '', yes='옮기기', no='그대로 두기') is True


# ---------------------------------------------------------------- the name Windows shows

def test_the_program_is_called_kakaotalk_workspace():
    assert dialogs.name(True) == '카카오톡 Workspace' and dialogs.name(False) == 'KakaoTalk Workspace'
    assert dialogs.APP_ID == 'KakaoTalkUI.MCP.Workspace'        # no spaces, under 128 characters: what Windows asks of it


def test_windows_is_told_the_name_and_the_picture_for_notices():
    from pathlib import Path
    told = dialogs.identity(True)
    assert told['DisplayName'] == '카카오톡 Workspace'
    assert Path(told['IconUri']).name == 'button.png' and Path(told['IconUri']).is_file()


def test_identify_names_this_process_and_keeps_the_name_for_this_user(monkeypatch):
    import winreg
    kept, named = {}, []

    class Key:
        def __init__(self, path):
            self.path = path

        def __enter__(self):
            return self

        def __exit__(self, *problem):
            return False

    monkeypatch.setattr(winreg, 'CreateKey', lambda root, path: Key((root, path)))
    monkeypatch.setattr(winreg, 'SetValueEx', lambda key, value, zero, kind, data: kept.update({(key.path, value): (kind, data)}))
    monkeypatch.setattr(dialogs, '_name_process', named.append)
    dialogs.identify()
    where = (winreg.HKEY_CURRENT_USER, r'Software\Classes\AppUserModelId' + chr(92) + dialogs.APP_ID)
    assert kept[(where, 'DisplayName')] == (winreg.REG_SZ, dialogs.name())
    assert kept[(where, 'IconUri')][1].endswith('button.png')
    assert named == [dialogs.APP_ID]


def test_a_registry_that_cannot_be_written_does_not_stop_the_program(monkeypatch):
    import winreg

    def refuse(root, path):
        raise OSError('no')

    named = []
    monkeypatch.setattr(winreg, 'CreateKey', refuse)
    monkeypatch.setattr(dialogs, '_name_process', named.append)
    dialogs.identify()
    assert named == [dialogs.APP_ID]


def test_the_taskbar_is_told_how_to_show_and_start_a_window():
    from pathlib import Path
    told = dialogs.taskbar_facts([r'C:\Program Files\x\pythonw.exe', '-m', 'kakao_mcp', '--view'])
    assert told['id'] == dialogs.APP_ID and told['name'] == dialogs.name()
    assert told['command'] == r'"C:\Program Files\x\pythonw.exe" -m kakao_mcp --view'
    icon, _, index = told['icon'].rpartition(',')
    assert index == '0' and Path(icon).name == 'button.ico' and Path(icon).is_file()

"""Several communities and standalone groups in the settings (v1.46 part 1, D312): the old single-community file
still loads, each community keeps its groups, a name is confirmed once, a standalone group follows the same modes.
Moved out of test_whatsapp.py to keep that file under the size limit. Every name is made up."""

import pytest

from jarvis.whatsapp import community
from tests.test_whatsapp import GROUPS


def test_removing_a_community_takes_its_groups_out():
    community.confirm("Demo Council", GROUPS)
    same = community.add_community("demo   council")  # the same community, typed differently: nothing changes
    assert len(same["groups"]) == 3 and same["communities"] == ["Demo Council"]
    other = community.add_community("Other Club")
    assert other["communities"] == ["Demo Council", "Other Club"] and len(other["groups"]) == 3
    gone = community.remove_community("Demo Council")
    assert gone["groups"] == [] and gone["communities"] == ["Other Club"]
    with pytest.raises(community.Outside):
        community.check_target(gone, "Events")  # nothing is inside until the groups are confirmed again
    with pytest.raises(ValueError):
        community.add_community("  ✨ ")


def test_old_single_community_file_loads_unchanged():
    community.settings_file().write_text('community = "Core Team"\n[[groups]]\nname = "Events Team"\nmode = "auto"\n')
    s = community.load()
    assert s["communities"] == ["Core Team"]
    assert s["groups"][0] == {"name": "Events Team", "mode": "auto", "announcements": False, "community": "Core Team",
                              "archived": False, "join": False}  # D319: Join in is off until switched on
    community.save(s)
    text = community.settings_file().read_text()
    assert "communities" in text and "community =" not in text.split("[[groups]]")[0]
    assert community.load() == s


def test_two_communities_keep_their_own_groups():
    community.confirm("Core Team", [{"name": "Events Team"}])
    community.add_community("Demo Council")
    community.confirm("Demo Council", [{"name": "Tech Wing"}])
    assert [g["community"] for g in community.load()["groups"]] == ["Core Team", "Demo Council"]
    community.confirm("Core Team", [{"name": "Events Team"}])  # re-confirming the same names is fine
    assert len(community.load()["groups"]) == 2


def test_confirm_refuses_a_name_already_confirmed_elsewhere():
    community.confirm("Core Team", [{"name": "Events Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.add_groups([{"name": "Events Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.confirm("Demo Council", [{"name": "Events Team"}])
    community.add_groups([{"name": "Design Team"}])
    with pytest.raises(ValueError, match="already one of your chats"):
        community.confirm("Demo Council", [{"name": "Design Team"}])
    assert [g["name"] for g in community.load()["groups"]] == ["Events Team", "Design Team"]


def test_confirm_without_a_community_is_refused():
    with pytest.raises(ValueError):
        community.confirm("", [{"name": "Events Team"}])
    with pytest.raises(ValueError):
        community.confirm("  ✨ ", [{"name": "Events Team"}])
    assert community.load()["groups"] == [] and community.load()["communities"] == []


def test_the_confirm_command_needs_a_community():
    from tests.test_web import HEADERS, login, run_with_web, session

    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.post(f"{base}/api/whatsapp_confirm", json={"community": "", "groups": [{"name": "Events"}]},
                              headers=HEADERS) as r:
                assert r.status == 400
    run_with_web(check)
    assert community.load()["groups"] == []


def test_removing_a_community_takes_its_groups_out_of_the_boundary():
    community.confirm("Core Team", [{"name": "Events Team"}])
    community.remove_community("Core Team")
    with pytest.raises(community.Outside):
        community.check_target(community.load(), "Events Team")


def test_a_standalone_group_follows_the_same_modes_and_limits():
    community.add_groups([{"name": "Design Team"}])
    assert community.send_rule(community.load(), "Design Team") == "ask"  # starts in read
    community.set_mode("Design Team", "auto")
    assert community.send_rule(community.load(), "Design Team") == "auto"
    community.remove_group("Design Team")
    with pytest.raises(community.Outside):
        community.check_target(community.load(), "Design Team")


def test_the_web_ui_can_read_and_switch_the_community(capsys):
    from tests.test_web import HEADERS, login, run_with_web, session

    community.confirm("Demo Council", GROUPS)

    async def check(base):
        async with session() as s:
            await login(s, base)
            async with s.post(f"{base}/api/whatsapp", json={}, headers=HEADERS) as r:
                result = (await r.json())["result"]
                assert result["communities"] == ["Demo Council"] and len(result["groups"]) == 3
            async with s.post(f"{base}/api/whatsapp_add_community", json={"name": "Other Club"}, headers=HEADERS) as r:
                result = (await r.json())["result"]
                assert result["communities"] == ["Demo Council", "Other Club"]
                assert len(result["groups"]) == 3  # adding a community keeps the others' groups
            async with s.post(f"{base}/api/whatsapp_add_community", json={"name": " "}, headers=HEADERS) as r:
                assert r.status == 400

    run_with_web(check)
    assert "Other Club" not in capsys.readouterr().out  # the name never reaches the output or logs

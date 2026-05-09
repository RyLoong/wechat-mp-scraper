import json

import pytest
import respx
from httpx import Response

from wechat_mp_scraper.auth.session import SessionState


@pytest.mark.asyncio
@respx.mock
async def test_list_articles_parses_nested_publish_page_payload() -> None:
    from wechat_mp_scraper.wechat_mp.articles import list_articles
    from wechat_mp_scraper.wechat_mp.client import ApiClient

    publish_info = {
        "type": 9,
        "msgid": 1000000059,
        "sent_info": {"time": 1775641487, "func_flag": 32770, "is_send_all": True},
        "appmsgex": [
            {
                "aid": "2247484361_1",
                "title": "Reqable v3.1 新功能预览 - 接口文档",
                "cover": "https://mmbiz.qpic.cn/example.jpeg",
                "link": "https://mp.weixin.qq.com/s/nMlPM1og_KEW0HiI5yQ2_Q",
                "digest": "大家好，我们近期完成了3.1版本一个主要功能：接口文档。",
                "update_time": 1775641485,
                "appmsgid": 2247484361,
                "itemidx": 1,
                "author_name": "MegatronKing",
                "create_time": 1775641486,
            }
        ],
    }
    outer_payload = {
        "base_resp": {"ret": 0, "err_msg": "ok"},
        "is_admin": True,
        "publish_page": json.dumps(
            {
                "total_count": 58,
                "publish_count": 1,
                "masssend_count": 57,
                "publish_list": [
                    {"publish_type": 101, "publish_info": json.dumps(publish_info)}
                ],
            }
        ),
    }
    respx.get("https://mp.weixin.qq.com/cgi-bin/appmsgpublish").mock(
        return_value=Response(200, json=outer_payload)
    )

    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1", "slave_user": "gh_demo"},
            user_agent="ua",
        )
    )
    try:
        response = await list_articles(client, fakeid="Mzk0ODcxODM2Mg==")
    finally:
        await client.close()

    assert response.total_count == 58
    assert response.publish_count == 1
    assert response.masssend_count == 57
    assert len(response.items) == 1
    assert response.items[0].title == "Reqable v3.1 新功能预览 - 接口文档"
    assert response.items[0].url == "https://mp.weixin.qq.com/s/nMlPM1og_KEW0HiI5yQ2_Q"
    assert response.items[0].aid == "2247484361_1"
    assert response.items[0].author_name == "MegatronKing"


@pytest.mark.asyncio
@respx.mock
async def test_list_articles_skips_malformed_publish_info_items() -> None:
    from wechat_mp_scraper.wechat_mp.articles import list_articles
    from wechat_mp_scraper.wechat_mp.client import ApiClient

    valid_publish_info = {
        "appmsgex": [
            {
                "aid": "2247484361_1",
                "title": "Reqable v3.1",
                "link": "https://mp.weixin.qq.com/s/valid",
                "update_time": 1775641485,
                "appmsgid": 2247484361,
                "itemidx": 1,
            }
        ],
    }

    outer_payload = {
        "base_resp": {"ret": 0, "err_msg": "ok"},
        "publish_page": json.dumps(
            {
                "total_count": 2,
                "publish_count": 1,
                "masssend_count": 1,
                "publish_list": [
                    {"publish_type": 101, "publish_info": ""},
                    {"publish_type": 101, "publish_info": json.dumps(valid_publish_info)},
                ],
            }
        ),
    }
    respx.get("https://mp.weixin.qq.com/cgi-bin/appmsgpublish").mock(
        return_value=Response(200, json=outer_payload)
    )

    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1", "slave_user": "gh_demo"},
            user_agent="ua",
        )
    )
    try:
        response = await list_articles(client, fakeid="Mzk0ODcxODM2Mg==")
    finally:
        await client.close()

    assert len(response.items) == 1
    assert response.items[0].title == "Reqable v3.1"
    assert response.items[0].url == "https://mp.weixin.qq.com/s/valid"


@pytest.mark.asyncio
async def test_list_articles_rejects_blank_fakeid() -> None:
    from wechat_mp_scraper.wechat_mp.articles import list_articles
    from wechat_mp_scraper.wechat_mp.client import ApiClient

    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    try:
        with pytest.raises(ValueError, match="fakeid must not be empty"):
            await list_articles(client, fakeid="   ")
    finally:
        await client.close()

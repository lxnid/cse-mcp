"""Offline tests: cse.lk is replaced by canned responses, so these run anywhere.

Run the optional live check against the real API with:  uv run pytest -m live
"""

from __future__ import annotations

import json
from datetime import date

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from cse_mcp import server
from cse_mcp.client import CSEClient, CSEError, document_url, normalize_symbol

FAKE_API = {
    "marketStatus": {"status": "Market Open"},
    "aspiData": {"value": 22123.39, "change": 592.02, "percentage": 2.7495, "highValue": 22162.94, "lowValue": 21528.76, "timestamp": 1794302414031},
    "snpData": {"value": 6368.12, "change": 224.97, "percentage": 3.66, "timestamp": 1794301218967},
    "marketSummery": {"tradeVolume": 7.9595108889e9, "shareVolume": 253922597, "trades": 44300, "tradeDate": 1794302414031},
    "tradeSummary": {
        "reqTradeSummery": [
            {"symbol": "HNB.N0000", "name": "HATTON NATIONAL BANK PLC", "price": 415.0, "percentageChange": 3.81, "turnover": 4.5e8, "marketCap": 1.9e11},
            {"symbol": "COMB.N0000", "name": "COMMERCIAL BANK OF CEYLON PLC", "price": 225.25, "percentageChange": 4.28, "turnover": 3.4e8, "marketCap": 3.5e11},
            {"symbol": "JKH.N0000", "name": "JOHN KEELLS HOLDINGS PLC", "price": 19.7, "percentageChange": 2.6, "turnover": 2.7e8, "marketCap": 3.4e11},
        ]
    },
    "companyInfoSummery": {
        "reqSymbolInfo": {"id": 297, "symbol": "JKH.N0000", "name": "JOHN KEELLS HOLDINGS PLC", "lastTradedPrice": 19.7, "previousClose": 19.2, "ytdHiPrice": 23.4, "ytdLowPrice": 17.5},
        "reqSymbolBetaInfo": {"triASIBetaValue": 1.0031595},
        "reqLogo": {"path": "upload_logo/jkh.jpeg"},
    },
    "companyChartDataByStock": {
        "chartData": [
            # 09:30 and 09:40 fall in the same 15-minute bar; 09:50 starts the next one.
            {"t": 1794283200000, "p": 19.3, "q": 100},
            {"t": 1794283800000, "p": 19.6, "q": 50},
            {"t": 1794284400000, "p": 19.5, "q": 10},
        ]
    },
    "detailedTrades": {
        "reqDetailTrades": [
            {"symbol": "JKH.N0000", "name": "JOHN KEELLS HOLDINGS PLC", "price": 19.8, "qty": 100, "trades": 2},
            {"symbol": "JKH.N0000", "name": "JOHN KEELLS HOLDINGS PLC", "price": 19.6, "qty": 300, "trades": 3},
            {"symbol": "ABAN.N0000", "name": "ABANS ELECTRICALS PLC", "price": 1050.0, "qty": 9, "trades": 1},
        ]
    },
    "allSectors": [
        {"sectorId": 238, "symbol": "BNK", "name": "Banks", "indexName": "S&P/CSE Banks Industry Group Index", "indexValue": 1864.83, "percentage": 3.69},
        {"sectorId": 223, "symbol": "EGY", "name": "Energy", "indexName": "S&P/CSE Energy Industry Group Index", "indexValue": 2824.15, "percentage": 2.6},
    ],
    "chartData": [{"d": 1794283200000, "v": 100.0}, {"d": 1794369600000, "v": 110.0}],
    "getFinancialAnnouncement": {
        "reqFinancialAnnouncemnets": [
            {"uploadedDate": "10 Nov 2026", "name": "JOHN KEELLS HOLDINGS PLC", "symbol": "JKH", "fileText": "Interim Financial Statements", "path": "cmt/upload_report_file/1 a.pdf"},
            {"uploadedDate": "09 Nov 2026", "name": "AGALAWATTE PLANTATIONS PLC", "symbol": "AGAL", "fileText": "Interim Financial Statements", "path": "cmt/upload_report_file/2.pdf"},
        ]
    },
}


# cse.lk's announcement search (/api/smd) and a company page's announcement list
# (/api/getAnnouncementByCompany). Field names and date formats copied from the
# live site in Dec 2026: smd uses "dd-mm-yyyy", the company list "26 Feb 2026".
SMD_CATEGORIES = ["ANNUAL GENERAL MEETING - INITIAL", "CASH DIVIDEND", "CASH DIVIDEND (DATES TO BE NOTIFIED)", "RIGHTS ISSUE", "SCRIP DIVIDEND"]
SMD_ROWS = {
    "CASH DIVIDEND": [
        {"id": 1, "symbol": "COMB", "company": "COMMERCIAL BANK OF CEYLON PLC", "votingDivPerShare": 8, "nonVotingDivPerShare": 8,
         "firstAndFinal": True, "finalDividend": False, "typeFirstInt": False,
         "xd": "02-04-2026", "recordDate": "06-04-2026", "payment": "24-04-2026", "dateOfAnnouncement": "26-02-2026"},
        {"id": 2, "symbol": "COMB", "company": "COMMERCIAL BANK OF CEYLON PLC", "votingDivPerShare": 7.5, "nonVotingDivPerShare": 7.5,
         "firstAndFinal": True, "xd": "01-04-2025", "payment": "23-04-2025", "dateOfAnnouncement": "28-02-2025"},
        {"id": 3, "symbol": "HNB", "company": "HATTON NATIONAL BANK PLC", "votingDivPerShare": 5.0, "nonVotingDivPerShare": 5.0,
         "typeSecondInt": True, "xd": "30-12-2026", "recordDate": "31-12-2026", "payment": "12-01-2027", "dateOfAnnouncement": "18-12-2026"},
        {"id": 4, "symbol": "JINS", "company": "JANASHAKTHI INSURANCE PLC", "votingDivPerShare": 7.95, "nonVotingDivPerShare": 0,
         "typeFirstInt": True, "remarks": "Interim Dividend of LKR 7.95 per share",
         "xd": "04-12-2026", "recordDate": "07-12-2026", "payment": "24-12-2026", "dateOfAnnouncement": "25-11-2026"},
        {"id": 5, "symbol": "JKH", "company": "JOHN KEELLS HOLDINGS PLC", "votingDivPerShare": 0.5, "nonVotingDivPerShare": 0,
         "xd": "15-12-2026", "payment": "08-01-2027", "dateOfAnnouncement": "01-12-2026", "remarks": "Interim dividend"},
    ],
    "CASH DIVIDEND (DATES TO BE NOTIFIED)": [
        {"id": 6, "symbol": "DIAL", "company": "DIALOG AXIATA PLC", "votingDivPerShare": 1.2, "dateOfAnnouncement": "20-12-2026"},
    ],
    "RIGHTS ISSUE": [
        {"id": 7, "symbol": "GFCP", "company": "GALLE FACE CAPITAL PARTNERS PLC", "dateOfAnnouncement": "22-12-2026", "remarks": "Rights issue 1 for 4"},
    ],
}
COMPANY_ROWS = {
    "COMB.N0000": [
        {"id": 33414, "announcementCategory": "RATING REVIEW", "company": "COMMERCIAL BANK OF CEYLON PLC", "symbol": None, "dateOfAnnouncement": "05 Nov 2026"},
        {"id": 33300, "announcementCategory": "ANNUAL GENERAL MEETING - INITIAL", "company": "COMMERCIAL BANK OF CEYLON PLC", "symbol": None,
         "dateOfAnnouncement": "30 Oct 2026", "agmDate": "31 Mar 2027"},
        {"id": 30058, "announcementCategory": "CASH DIVIDEND", "company": "COMMERCIAL BANK OF CEYLON PLC", "symbol": None, "dateOfAnnouncement": "26 Feb 2026"},
    ],
}
SMD_REQUESTS: list[dict] = []


def _in_range(row_day: str, body: dict) -> bool:
    d, m, y = row_day.split("-")
    return body["fromDate"] <= f"{y}-{m}-{d}" <= body["toDate"]


def fake_smd(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    SMD_REQUESTS.append(body)
    if not body.get("allCompanies"):
        return httpx.Response(400, json={"validationFailures": [{"field": "Company error", "code": "one or more company should select"}]})
    wanted = SMD_ROWS if body["allCategories"] else {c: SMD_ROWS.get(c, []) for c in body["categories"]}
    if "CASH DIVIDEND" in wanted:  # cse.lk sends both cash dividend groups together
        wanted = {**wanted, "CASH DIVIDEND (DATES TO BE NOTIFIED)": SMD_ROWS["CASH DIVIDEND (DATES TO BE NOTIFIED)"]}
    dated = {k: [r for r in v if _in_range(r["dateOfAnnouncement"], body)] for k, v in wanted.items()}
    return httpx.Response(200, json={"Financial Statements": [], "Announcement": dated, "CSE Reports": []})


def fake_cse(request: httpx.Request) -> httpx.Response:
    endpoint = request.url.path.rsplit("/", 1)[-1]
    if request.url.path.endswith("/smd/categories"):
        return httpx.Response(200, json=SMD_CATEGORIES) if request.method == "GET" else httpx.Response(405)
    if endpoint == "smd":
        return fake_smd(request)
    form = dict(httpx.QueryParams(request.content.decode()))
    if endpoint == "getAnnouncementByCompany":
        rows = [r for r in COMPANY_ROWS.get(form["symbol"], []) if form["fromDate"] <= server._day(r["dateOfAnnouncement"]).isoformat() <= form["toDate"]]
        return httpx.Response(200, json={"reqCompanyAnnouncement": rows})
    if endpoint == "companyInfoSummery" and form.get("symbol") != "JKH.N0000":
        return httpx.Response(404)
    if endpoint == "chartData" and "period" not in form:
        return httpx.Response(400, json={"apierror": {"message": "period parameter is missing"}})
    if endpoint not in FAKE_API:
        return httpx.Response(404)
    return httpx.Response(200, content=json.dumps(FAKE_API[endpoint]))


@pytest.fixture(autouse=True)
def offline_client(monkeypatch):
    monkeypatch.setattr(server, "client", CSEClient(transport=httpx.MockTransport(fake_cse)))
    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 23))


# ---------------------------------------------------------------- helpers


def test_normalize_symbol():
    assert normalize_symbol(" jkh ") == "JKH.N0000"
    assert normalize_symbol("comb.x0000") == "COMB.X0000"
    with pytest.raises(CSEError):
        normalize_symbol("  ")


def test_document_url():
    assert document_url("cmt/upload_report_file/a b.pdf") == "https://cdn.cse.lk/cmt/upload_report_file/a%20b.pdf"
    assert document_url("upload_report_file/x.pdf") == "https://cdn.cse.lk/cmt/upload_report_file/x.pdf"
    assert document_url(None) is None


def test_cse_error_is_shown_to_the_ai():
    # ToolErrors keep their message when sent back to the model.
    assert issubclass(CSEError, ToolError)


# ---------------------------------------------------------------- tools


async def test_market_overview():
    result = await server.get_market_overview()
    assert result["market_status"] == "Market Open"
    assert result["aspi"]["change_pct"] == 2.75
    assert result["today"]["trades"] == 44300
    assert result["aspi"]["as_of"].startswith("2026-11-10")


async def test_list_stocks_search_and_sort():
    result = await server.list_stocks(query="bank", sort_by="change_pct")
    assert result["matches"] == 2
    assert [s["symbol"] for s in result["stocks"]] == ["COMB.N0000", "HNB.N0000"]

    by_symbol = await server.list_stocks(sort_by="symbol", limit=0)
    assert [s["symbol"] for s in by_symbol["stocks"]] == ["COMB.N0000", "HNB.N0000", "JKH.N0000"]


async def test_get_stock():
    result = await server.get_stock("jkh")
    assert result["symbol"] == "JKH.N0000"
    assert result["ranges"]["year_to_date"] == {"high": 23.4, "low": 17.5}
    assert result["beta"]["vs_aspi"] == 1.0
    assert result["logo_url"] == "https://cdn.cse.lk/cmt/upload_logo/jkh.jpeg"


async def test_get_stock_unknown_symbol():
    with pytest.raises(CSEError, match="not found"):
        await server.get_stock("NOPE")


async def test_intraday_history_is_bucketed():
    result = await server.get_price_history("JKH", period="today")
    bars = result["bars"]
    assert len(bars) == 2
    assert bars[0] == {"time": "2026-11-10 09:30", "open": 19.3, "high": 19.6, "low": 19.3, "close": 19.6, "share_volume": 150}
    assert result["summary"]["start"] == 19.2  # previous close
    assert result["summary"]["end"] == 19.5


async def test_trades_by_price_filters_other_symbols():
    result = await server.get_trades_by_price("JKH")
    assert result["total_shares"] == 400
    assert result["vwap"] == 19.65
    assert [lv["price"] for lv in result["levels"]] == [19.8, 19.6]


async def test_index_history_resolves_names():
    aspi = await server.get_index_history("ASPI", period="1w")
    assert aspi["index_id"] == 1
    assert aspi["summary"]["change_pct"] == 10.0

    assert (await server.get_index_history("S&P SL20"))["index_id"] == 40
    assert (await server.get_index_history("bank"))["index_id"] == 238
    assert (await server.get_index_history("EGY"))["index_id"] == 223
    with pytest.raises(CSEError):
        await server.get_index_history("not-an-index")


async def test_announcements_filter():
    result = await server.get_announcements("financial", query="JKH.N0000")
    assert result["matches"] == 1
    item = result["announcements"][0]
    assert item["company"] == "JOHN KEELLS HOLDINGS PLC"
    assert item["document_url"].endswith("1%20a.pdf")


async def test_sample_keeps_first_and_last():
    rows = list(range(100))
    sampled = server._sample(rows, 5)
    assert sampled[0] == 0 and sampled[-1] == 99 and len(sampled) == 5


async def test_all_tools_registered():
    names = {t.name for t in await server.mcp.list_tools()}
    assert names == {
        "get_market_overview", "get_top_movers", "list_stocks", "get_sector_indices",
        "get_market_daily_summary", "get_stock", "get_price_history", "get_trades_by_price",
        "get_index_history", "get_announcements", "get_dividends", "get_dividend_calendar",
        "get_dividend_summary", "search_announcements",
    }


# ---------------------------------------------------------------- dividends and announcement search


def test_day_parses_cse_date_formats():
    assert server._day("04-12-2026") == date(2026, 12, 4)  # smd: day first
    assert server._day("25-11-2026 05:09:15 PM") == date(2026, 11, 25)
    assert server._day("26 Feb 2026") == date(2026, 2, 26)  # company announcement list
    assert server._day("31/12/2025") == date(2025, 12, 31)  # financialYear
    assert server._day("2025-11-20") == date(2025, 11, 20)
    assert server._day(1775413800000) == date(2026, 4, 6)  # recordDate on the detail view (epoch ms)
    assert server._day("TBA") is None and server._day(None) is None


async def test_dividends_market_wide():
    result = await server.get_dividends()
    body = SMD_REQUESTS[-1]
    assert body["allCompanies"] is True and body["allCategories"] is False
    assert body["categories"] == server.DIVIDEND_CATEGORIES
    assert body["toDate"] == "2026-12-23" and body["fromDate"] == "2025-08-25"  # 365 + 120 days back
    by_symbol = {(d["symbol"], d.get("xd_date")): d for d in result["dividends"]}
    hnb = by_symbol[("HNB", "2026-12-30")]
    assert hnb["status"] == "upcoming" and hnb["type"] == "2nd interim" and hnb["payment_date"] == "2027-01-12"
    jins = by_symbol[("JINS", "2026-12-04")]
    assert jins["status"] == "awaiting_payment" and jins["type"] == "1st interim" and "dps_non_voting" not in jins
    assert by_symbol[("DIAL", None)]["status"] == "dates_pending"
    assert by_symbol[("COMB", "2026-04-02")]["status"] == "paid"
    assert ("COMB", "2025-04-01") not in by_symbol  # older than a year
    assert all(d["symbol"] != "GFCP" for d in result["dividends"])  # rights issue isn't a dividend


async def test_dividends_filters():
    comb = await server.get_dividends("comb.n0000", days_back=0)
    assert SMD_REQUESTS[-1]["fromDate"] == "2020-12-24"  # full 6-year history
    assert [d["xd_date"] for d in comb["dividends"]] == ["2026-04-02", "2025-04-01"]
    assert comb["dividends"][0]["dps_voting"] == 8 and comb["dividends"][0]["type"] == "first and final"
    upcoming = await server.get_dividends(status="upcoming")
    assert [d["symbol"] for d in upcoming["dividends"]] == ["HNB"]
    recent = await server.get_dividends("COMB", days_back=200)
    assert recent["matches"] == 0


async def test_dividend_calendar():
    result = await server.get_dividend_calendar(days_ahead=30)
    assert [(e["date"], e["event"], e["symbol"]) for e in result["events"]] == [
        ("2026-12-24", "payment", "JINS"),
        ("2026-12-30", "xd", "HNB"),
        ("2027-01-08", "payment", "JKH"),
        ("2027-01-12", "payment", "HNB"),
    ]


async def test_dividend_summary_yield():
    result = await server.get_dividend_summary("JKH")
    assert result["trailing_12m_dps"] == 0.5
    assert result["trailing_12m_yield_pct"] == round(0.5 / 19.7 * 100, 2)
    assert result["next"]["status"] == "awaiting_payment"
    assert result["usual_xd_months"] == ["Dec"]


async def test_search_announcements_by_company():
    result = await server.search_announcements(symbols=["COMB"], categories=["agm"], days=90)
    assert result["matches"] == 1
    item = result["announcements"][0]
    assert item["symbol"] == "COMB" and item["agm_date"] == "31 Mar 2027"

    every = await server.search_announcements(symbols=["comb"], days=0)
    assert [i["category"] for i in every["announcements"]] == ["RATING REVIEW", "ANNUAL GENERAL MEETING - INITIAL", "CASH DIVIDEND"]


async def test_search_announcements_market_wide():
    rights = await server.search_announcements(categories=["rights"])
    assert SMD_REQUESTS[-1]["categories"] == ["RIGHTS ISSUE"] and SMD_REQUESTS[-1]["fromDate"] == "2026-11-23"
    assert rights["categories"] == ["RIGHTS ISSUE"] and rights["matches"] == 1

    everything = await server.search_announcements(days=0, limit=50)
    assert SMD_REQUESTS[-1]["allCategories"] is True
    assert everything["matches"] == sum(len(v) for v in SMD_ROWS.values())
    assert everything["announcements"][0]["company"] == "GALLE FACE CAPITAL PARTNERS PLC"  # newest first


async def test_search_announcements_unknown_category():
    with pytest.raises(CSEError, match="cse.lk categories"):
        await server.search_announcements(categories=["moon landing"])


# ---------------------------------------------------------------- live (opt-in)


@pytest.mark.live
async def test_live_api(monkeypatch):
    monkeypatch.setattr(server, "client", CSEClient())
    overview = await server.get_market_overview()
    assert overview["aspi"]["value"] > 0
    stock = await server.get_stock("JKH")
    assert stock["name"] == "JOHN KEELLS HOLDINGS PLC"


@pytest.mark.live
async def test_live_dividends_and_search(monkeypatch):
    """Checks the /api/smd shapes this server relies on (run before releasing)."""
    monkeypatch.setattr(server, "client", CSEClient())
    assert "CASH DIVIDEND" in await server._announcement_categories()
    dividends = (await server.get_dividends(days_back=0, limit=500))["dividends"]
    assert dividends, "no cash dividends returned"
    assert any(d.get("dps_voting") for d in dividends), "dividend per share field not found"
    assert any(d.get("xd_date") for d in dividends), "XD date field not found or not parsed"
    comb = await server.get_dividend_summary("COMB")
    assert comb["history"], "COMB has paid cash dividends for years"
    assert any(d.get("dps_voting") == 8 and d.get("xd_date") == "2026-04-02" for d in comb["history"])
    found = await server.search_announcements(symbols=["COMB"], days=0)
    assert found["matches"] > 50

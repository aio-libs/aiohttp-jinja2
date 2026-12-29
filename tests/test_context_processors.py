import jinja2
from aiohttp import web

import aiohttp_jinja2


async def test_context_processors(aiohttp_client):
    @aiohttp_jinja2.template("tmpl.jinja2")
    async def func(request):
        return {"bar": 2}

    app = web.Application(middlewares=[aiohttp_jinja2.context_processors_middleware])
    aiohttp_jinja2.setup(
        app,
        loader=jinja2.DictLoader(
            {"tmpl.jinja2": "foo: {{ foo }}, bar: {{ bar }}, path: {{ request.path }}"}
        ),
    )

    async def processor(request: web.Request) -> dict[str, str | int]:
        return {"foo": 1, "bar": "should be overwriten"}

    f: tuple[aiohttp_jinja2._ContextProcessor, ...] = (
        aiohttp_jinja2.request_processor,
        processor,
    )
    app[aiohttp_jinja2.APP_CONTEXT_PROCESSORS_KEY] = f

    app.router.add_get("/", func)

    client = await aiohttp_client(app)

    resp = await client.get("/")
    assert 200 == resp.status
    txt = await resp.text()
    assert "foo: 1, bar: 2, path: /" == txt


async def test_nested_context_processors(aiohttp_client):
    @aiohttp_jinja2.template("tmpl.jinja2")
    async def func(request):
        return {"bar": 2}

    subapp = web.Application(middlewares=[aiohttp_jinja2.context_processors_middleware])
    aiohttp_jinja2.setup(
        subapp,
        loader=jinja2.DictLoader(
            {
                "tmpl.jinja2": "foo: {{ foo }}, bar: {{ bar }}, "
                "baz: {{ baz }}, path: {{ request.path }}"
            }
        ),
    )

    async def subprocessor(request):
        return {"foo": 1, "bar": "should be overwriten"}

    subapp[aiohttp_jinja2.APP_CONTEXT_PROCESSORS_KEY] = (
        aiohttp_jinja2.request_processor,
        subprocessor,
    )

    subapp.router.add_get("/", func)

    app = web.Application(middlewares=[aiohttp_jinja2.context_processors_middleware])
    aiohttp_jinja2.setup(app, loader=jinja2.DictLoader({}))

    async def processor(request):
        return {"baz": 5}

    app[aiohttp_jinja2.APP_CONTEXT_PROCESSORS_KEY] = (
        aiohttp_jinja2.request_processor,
        processor,
    )

    app.add_subapp("/sub/", subapp)

    client = await aiohttp_client(app)

    resp = await client.get("/sub/")
    assert 200 == resp.status
    txt = await resp.text()
    assert "foo: 1, bar: 2, baz: 5, path: /sub/" == txt


async def test_context_is_response(aiohttp_client):
    @aiohttp_jinja2.template("tmpl.jinja2")
    async def func(request):
        raise web.HTTPForbidden()

    app = web.Application()
    aiohttp_jinja2.setup(app, loader=jinja2.DictLoader({"tmpl.jinja2": "template"}))

    app.router.add_route("GET", "/", func)
    client = await aiohttp_client(app)

    resp = await client.get("/")
    assert 403 == resp.status


async def test_context_processors_new_setup_style(aiohttp_client):
    @aiohttp_jinja2.template("tmpl.jinja2")
    async def func(request):
        return {"bar": 2}

    async def processor(request):
        return {"foo": 1, "bar": "should be overwriten"}

    app = web.Application()
    aiohttp_jinja2.setup(
        app,
        loader=jinja2.DictLoader(
            {
                "tmpl.jinja2": "foo: {{ foo }}, bar: {{ bar }}, "
                "path: {{ request.path }}"
            }
        ),
        context_processors=(aiohttp_jinja2.request_processor, processor),
    )

    app.router.add_route("GET", "/", func)
    client = await aiohttp_client(app)

    resp = await client.get("/")
    assert 200 == resp.status
    txt = await resp.text()
    assert "foo: 1, bar: 2, path: /" == txt


async def test_context_not_tainted(aiohttp_client):
    global_context = {"version": 1}

    @aiohttp_jinja2.template("tmpl.jinja2")
    async def func(request):
        return global_context

    async def processor(request):
        return {"foo": 1}

    app = web.Application()
    aiohttp_jinja2.setup(
        app,
        loader=jinja2.DictLoader({"tmpl.jinja2": "foo: {{ foo }}"}),
        context_processors=[processor],
    )

    app.router.add_get("/", func)
    client = await aiohttp_client(app)

    resp = await client.get("/")
    assert 200 == resp.status
    txt = await resp.text()
    assert "foo: 1" == txt

    assert "foo" not in global_context


async def test_context_processors_from_multiple_setups(aiohttp_client):
    calls = []

    @aiohttp_jinja2.template("tmpl.jinja2")
    async def func(request):
        return {}

    async def first_processor(request):
        calls.append("first")
        return {"foo": 1}

    async def second_processor(request):
        calls.append("second")
        return {"bar": 2}

    app = web.Application()
    loader = jinja2.DictLoader({"tmpl.jinja2": "foo: {{ foo }}, bar: {{ bar }}"})
    aiohttp_jinja2.setup(app, loader=loader, context_processors=[first_processor])
    second_key = web.AppKey("second_env", jinja2.Environment)
    aiohttp_jinja2.setup(
        app,
        loader=loader,
        app_key=second_key,
        context_processors=[second_processor],
    )

    app.router.add_get("/", func)
    client = await aiohttp_client(app)

    resp = await client.get("/")
    assert 200 == resp.status
    assert "foo: 1, bar: 2" == await resp.text()
    assert ["first", "second"] == calls

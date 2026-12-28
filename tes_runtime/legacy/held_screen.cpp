#include "held_screen.h"

#include <windows.h>

#include <d3d11.h>
#include <d3dcompiler.h>

#include <algorithm>
#include <atomic>
#include <cstring>

#include "addresses.h"
#include "engine.h"
#include "ids.h"
#include "log.h"

namespace tesruntime::mw {

namespace {

// How long one menu melts into the next, VR's fade, and the longest a menu that never comes is waited for.
constexpr float kDissolveSeconds = 0.4f, kFadeSeconds = 0.2f, kLongestWait = 2.0f;
constexpr float kLongestStep = 0.05f;
constexpr const char* kCompiler = "d3dcompiler_47.dll";

// A triangle over the whole screen, and the kept picture point for point; the blend factor is how much of it shows.
constexpr const char* kShader =
    "Texture2D kept : register(t0);"
    "float4 vs(uint i : SV_VertexID) : SV_Position { return float4(i == 1 ? 3 : -1, i == 2 ? 3 : -1, 0, 1); }"
    "float4 ps(float4 at : SV_Position) : SV_Target { return float4(kept.Load(int3(at.xy, 0)).rgb, 1); }";

// VR's: whether it fades out or in, whether to black, for how long, and what its own callers pass as the rest.
using FadeFn = void (*)(int out, int black, float seconds, int, float after, bool, void*);

template <class T>
void Drop(T*& object) {
    if (object) object->Release();
    object = nullptr;
}

enum class State { Off, Asked, Held, Dissolving, Black };
std::atomic<State> g_state{State::Off};

ID3D11Device** g_device = nullptr;
FadeFn g_fade = nullptr;
long long g_since = 0;
float g_waited = 0, g_left = 0;
void (*g_change)() = nullptr;
bool (*g_nextReady)() = nullptr;

ID3D11Texture2D* g_kept = nullptr;
ID3D11ShaderResourceView* g_view = nullptr;
ID3D11VertexShader* g_vertex = nullptr;
ID3D11PixelShader* g_pixel = nullptr;
ID3D11BlendState* g_blend = nullptr;
ID3D11DepthStencilState* g_depth = nullptr;
ID3D11RasterizerState* g_raster = nullptr;

// ------------------------------------------------------------- the pieces

ID3DBlob* Compiled(const char* entry, const char* profile) {
    static const HMODULE compiler = LoadLibraryA(kCompiler);
    static const auto compile =
        compiler ? reinterpret_cast<pD3DCompile>(GetProcAddress(compiler, "D3DCompile")) : nullptr;
    ID3DBlob* code = nullptr;
    if (compile) compile(kShader, std::strlen(kShader), nullptr, nullptr, nullptr, entry, profile, 0, 0, &code, nullptr);
    return code;
}

bool MakeStates(ID3D11Device* device) {
    D3D11_BLEND_DESC blend{};
    auto& target = blend.RenderTarget[0];
    target.BlendEnable = TRUE;
    target.SrcBlend = D3D11_BLEND_BLEND_FACTOR;
    target.DestBlend = D3D11_BLEND_INV_BLEND_FACTOR;
    target.SrcBlendAlpha = D3D11_BLEND_ZERO;
    target.DestBlendAlpha = D3D11_BLEND_ONE;
    target.BlendOp = target.BlendOpAlpha = D3D11_BLEND_OP_ADD;
    target.RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
    D3D11_RASTERIZER_DESC raster{};
    raster.FillMode = D3D11_FILL_SOLID;
    raster.CullMode = D3D11_CULL_NONE;
    const D3D11_DEPTH_STENCIL_DESC depth{
        FALSE, D3D11_DEPTH_WRITE_MASK_ZERO, D3D11_COMPARISON_ALWAYS, FALSE, 0, 0,
        {D3D11_STENCIL_OP_KEEP, D3D11_STENCIL_OP_KEEP, D3D11_STENCIL_OP_KEEP, D3D11_COMPARISON_ALWAYS},
        {D3D11_STENCIL_OP_KEEP, D3D11_STENCIL_OP_KEEP, D3D11_STENCIL_OP_KEEP, D3D11_COMPARISON_ALWAYS}};
    return SUCCEEDED(device->CreateBlendState(&blend, &g_blend)) &&
           SUCCEEDED(device->CreateRasterizerState(&raster, &g_raster)) &&
           SUCCEEDED(device->CreateDepthStencilState(&depth, &g_depth));
}

// The shaders and states, made once.
bool Ready(ID3D11Device* device) {
    if (g_depth) return true;
    ID3DBlob* vertex = Compiled("vs", "vs_5_0");
    ID3DBlob* pixel = Compiled("ps", "ps_5_0");
    const bool made =
        vertex && pixel &&
        SUCCEEDED(device->CreateVertexShader(vertex->GetBufferPointer(), vertex->GetBufferSize(), nullptr, &g_vertex)) &&
        SUCCEEDED(device->CreatePixelShader(pixel->GetBufferPointer(), pixel->GetBufferSize(), nullptr, &g_pixel)) &&
        MakeStates(device);
    Drop(vertex);
    Drop(pixel);
    return made;
}

// ------------------------------------------------------------- keep and draw

void Forget() {
    Drop(g_view);
    Drop(g_kept);
    g_state = State::Off;
}

// A texture of the target's own shape that a shader can read.
bool MakeKept(ID3D11Device* device, D3D11_TEXTURE2D_DESC shape, DXGI_FORMAT format) {
    shape.MipLevels = shape.ArraySize = 1;
    shape.SampleDesc = {1, 0};
    shape.Usage = D3D11_USAGE_DEFAULT;
    shape.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    shape.CPUAccessFlags = shape.MiscFlags = 0;
    D3D11_SHADER_RESOURCE_VIEW_DESC view{};
    view.Format = format;
    view.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
    view.Texture2D.MipLevels = 1;
    return SUCCEEDED(device->CreateTexture2D(&shape, nullptr, &g_kept)) &&
           SUCCEEDED(device->CreateShaderResourceView(g_kept, &view, &g_view));
}

// Copies what the menus are drawn on.
bool Keep(ID3D11Device* device, ID3D11DeviceContext* context) {
    Drop(g_view);
    Drop(g_kept);
    ID3D11RenderTargetView* target = nullptr;
    context->OMGetRenderTargets(1, &target, nullptr);
    if (!target) return false;
    D3D11_RENDER_TARGET_VIEW_DESC seen;
    target->GetDesc(&seen);
    ID3D11Resource* screen = nullptr;
    target->GetResource(&screen);
    D3D11_TEXTURE2D_DESC shape;
    static_cast<ID3D11Texture2D*>(screen)->GetDesc(&shape);
    const bool kept = MakeKept(device, shape, seen.Format);
    if (kept && shape.SampleDesc.Count > 1) {
        context->ResolveSubresource(g_kept, 0, screen, 0, seen.Format);
    } else if (kept) {
        context->CopySubresourceRegion(g_kept, 0, 0, 0, 0, screen, 0, nullptr);
    }
    Drop(screen);
    Drop(target);
    return kept;
}

// What the drawing changes, put back as the menus' own renderer left it.
struct Saved {
    ID3D11DeviceContext* context;
    ID3D11InputLayout* layout = nullptr;
    D3D11_PRIMITIVE_TOPOLOGY topology{};
    ID3D11VertexShader* vertex = nullptr;
    ID3D11GeometryShader* geometry = nullptr;
    ID3D11HullShader* hull = nullptr;
    ID3D11DomainShader* domain = nullptr;
    ID3D11PixelShader* pixel = nullptr;
    ID3D11ShaderResourceView* view = nullptr;
    ID3D11BlendState* blend = nullptr;
    float factor[4] = {};
    UINT mask = 0, stencil = 0;
    ID3D11DepthStencilState* depth = nullptr;
    ID3D11RasterizerState* raster = nullptr;

    explicit Saved(ID3D11DeviceContext* from) : context(from) {
        context->IAGetInputLayout(&layout);
        context->IAGetPrimitiveTopology(&topology);
        context->VSGetShader(&vertex, nullptr, nullptr);
        context->GSGetShader(&geometry, nullptr, nullptr);
        context->HSGetShader(&hull, nullptr, nullptr);
        context->DSGetShader(&domain, nullptr, nullptr);
        context->PSGetShader(&pixel, nullptr, nullptr);
        context->PSGetShaderResources(0, 1, &view);
        context->OMGetBlendState(&blend, factor, &mask);
        context->OMGetDepthStencilState(&depth, &stencil);
        context->RSGetState(&raster);
    }
    Saved(const Saved&) = delete;
    Saved& operator=(const Saved&) = delete;

    ~Saved() {
        context->IASetInputLayout(layout);
        context->IASetPrimitiveTopology(topology);
        context->VSSetShader(vertex, nullptr, 0);
        context->GSSetShader(geometry, nullptr, 0);
        context->HSSetShader(hull, nullptr, 0);
        context->DSSetShader(domain, nullptr, 0);
        context->PSSetShader(pixel, nullptr, 0);
        context->PSSetShaderResources(0, 1, &view);
        context->OMSetBlendState(blend, factor, mask);
        context->OMSetDepthStencilState(depth, stencil);
        context->RSSetState(raster);
        Drop(layout);
        Drop(vertex);
        Drop(geometry);
        Drop(hull);
        Drop(domain);
        Drop(pixel);
        Drop(view);
        Drop(blend);
        Drop(depth);
        Drop(raster);
    }
};

// Lays the kept screen over what is there, `share` of it.
void Lay(ID3D11DeviceContext* context, float share) {
    const Saved saved(context);
    const float factor[4] = {share, share, share, share};
    context->IASetInputLayout(nullptr);
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(g_vertex, nullptr, 0);
    context->GSSetShader(nullptr, nullptr, 0);
    context->HSSetShader(nullptr, nullptr, 0);
    context->DSSetShader(nullptr, nullptr, 0);
    context->PSSetShader(g_pixel, nullptr, 0);
    context->PSSetShaderResources(0, 1, &g_view);
    context->OMSetBlendState(g_blend, factor, 0xffffffff);
    context->OMSetDepthStencilState(g_depth, 0);
    context->RSSetState(g_raster);
    context->Draw(3, 0);
}

}  // namespace

bool InstallHeldScreen() {
    if (IsVr()) {
        g_fade = reinterpret_cast<FadeFn>(Resolve("FadeOutGame", ids::kFadeOutGame, nullptr));
    } else {
        g_device = reinterpret_cast<ID3D11Device**>(Resolve("D3D11 device", ids::kD3dDevice, nullptr));
    }
    Log("held screen: %s", g_fade ? "VR's fade" : g_device ? "ready" : "MISSING; menus change without it");
    return g_fade || g_device;
}

void HoldScreen(void (*change)(), bool (*ready)()) {
    g_change = change;
    g_nextReady = ready;
    g_since = 0;
    g_waited = 0;
    if (g_fade) g_fade(1, 1, kFadeSeconds, 0, 0.0f, false, nullptr);
    if (!g_fade && !g_device) return change();
    g_state = State::Asked;
}

bool ScreenBlack() {
    if (g_fade && g_state == State::Asked) {
        g_waited += SecondsSince(&g_since, kLongestStep);
        if (g_waited >= kFadeSeconds) g_state = State::Black;
    }
    return g_state != State::Asked;
}

void ShowScreen() {
    if (g_fade && g_state != State::Off) g_fade(0, 1, kFadeSeconds, 0, 0.0f, false, nullptr);
    g_state = State::Off;
}

bool HeldScreenShows() { return !g_fade && g_state != State::Off; }

// The kept screen's share of what is seen: slow to go, slow to end.
static float Share() { return g_left * g_left * (3.0f - 2.0f * g_left); }

// One frame of it. Asked again while it still dissolves, it keeps what is seen now, itself included.
static void Step(ID3D11Device* device, ID3D11DeviceContext* context) {
    if (g_state == State::Asked) {
        if (g_view) Lay(context, Share());
        g_state = Ready(device) && Keep(device, context) ? State::Held : State::Off;
        if (g_state == State::Off) Log("held screen: this frame could not be kept");
        g_left = 1.0f;
        return g_change();
    }
    const float seconds = SecondsSince(&g_since, kLongestStep);
    if (g_state == State::Held) {
        g_waited += seconds;
        if (g_nextReady() || g_waited > kLongestWait) g_state = State::Dissolving;
    } else {
        g_left = std::max(g_left - seconds / kDissolveSeconds, 0.0f);
    }
    if (g_left > 0.0f) {
        Lay(context, Share());
    } else {
        Forget();
    }
}

void DrawHeldScreen() {
    ID3D11Device* device = g_device && g_state != State::Off ? *g_device : nullptr;
    if (!device) return;
    ID3D11DeviceContext* context = nullptr;
    device->GetImmediateContext(&context);
    Step(device, context);
    Drop(context);
}

}  // namespace tesruntime::mw

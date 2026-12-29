#include "skip_prompt.h"

#include <windows.h>

#include <d3d11.h>
#include <objidl.h>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <iterator>
#include <vector>

// GDI+'s headers call min and max unqualified, and the build defines NOMINMAX.
namespace Gdiplus {
using std::max;
using std::min;
}  // namespace Gdiplus
#include <gdiplus.h>

#include "addresses.h"
#include "d3d_draw.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

// The layout on a screen 1080 high: the text, the cap around the key's name, the gaps and the shade behind it all.
constexpr float kScreenHeight = 1080, kTextSize = 26, kCapHeight = 42, kCapPad = 13, kCapRound = 8, kCapLine = 2.5f;
constexpr float kGap = 11, kShade = 18, kFromEdge = 40;
constexpr const wchar_t* kFont = L"Segoe UI";
constexpr const wchar_t* kBefore = L"Hold";
constexpr const wchar_t* kAfter = L"to skip";

// The picture's red is the ink (text and the cap's outline), its green the cap's body, its blue the shade.
constexpr const char* kShader =
    "Texture2D art : register(t0);"
    "cbuffer c : register(b0) { float2 origin; float2 size; float2 cap; float shown; float filled; };"
    "float4 vs(uint i : SV_VertexID) : SV_Position { return float4(i == 1 ? 3 : -1, i == 2 ? 3 : -1, 0, 1); }"
    "float4 ps(float4 at : SV_Position) : SV_Target {"
    "  float2 p = at.xy - origin;"
    "  if (any(p < 0) || any(p >= size)) discard;"
    "  float3 a = art.Load(int3(p, 0)).rgb;"
    "  float full = a.g * saturate(lerp(cap.x, cap.y, filled) - p.x + 0.5);"
    "  float dark = max(a.b * 0.5, a.g * 0.65);"
    "  float white = max(a.r * (1 - full), full * (1 - a.r));"
    "  return float4(white.xxx, max(max(dark, white), full)) * shown; }";

struct Constants {
    float origin[2], size[2], cap[2], shown, filled;
};

ID3D11Device** g_device = nullptr;
ID3D11VertexShader* g_vertex = nullptr;
ID3D11PixelShader* g_pixel = nullptr;
ID3D11Buffer* g_constants = nullptr;
ID3D11BlendState* g_blend = nullptr;
ID3D11RasterizerState* g_raster = nullptr;
ID3D11DepthStencilState* g_depth = nullptr;

// The prompt's picture, made for one key and one screen height.
struct Art {
    ID3D11ShaderResourceView* view = nullptr;
    std::string key;
    float screen = 0, width = 0, height = 0, capLeft = 0, capRight = 0;
};
Art g_art;

// ------------------------------------------------------------- the picture

std::wstring Wide(const std::string& text) {
    wchar_t out[96] = {};
    MultiByteToWideChar(CP_UTF8, 0, text.c_str(), -1, out, static_cast<int>(std::size(out)) - 1);
    return out;
}

void AddRound(Gdiplus::GraphicsPath* path, float x, float y, float w, float h, float r) {
    path->AddArc(x, y, 2 * r, 2 * r, 180, 90);
    path->AddArc(x + w - 2 * r, y, 2 * r, 2 * r, 270, 90);
    path->AddArc(x + w - 2 * r, y + h - 2 * r, 2 * r, 2 * r, 0, 90);
    path->AddArc(x, y + h - 2 * r, 2 * r, 2 * r, 90, 90);
    path->CloseFigure();
}

float TextWidth(const wchar_t* text, const Gdiplus::Font& font) {
    Gdiplus::Bitmap one(1, 1, PixelFormat32bppARGB);
    Gdiplus::Graphics on(&one);
    Gdiplus::RectF box;
    on.MeasureString(text, -1, &font, Gdiplus::PointF(0, 0), Gdiplus::StringFormat::GenericTypographic(), &box);
    return std::ceil(box.Width);
}

// One layer of the picture, drawn white on black by `paint`, into channel `channel` of `pixels`.
template <class Paint>
void Layer(int w, int h, int channel, std::vector<std::uint8_t>* pixels, Paint paint) {
    Gdiplus::Bitmap bitmap(w, h, PixelFormat32bppRGB);
    {
        Gdiplus::Graphics on(&bitmap);
        on.Clear(Gdiplus::Color(0, 0, 0));
        on.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
        on.SetTextRenderingHint(Gdiplus::TextRenderingHintAntiAlias);
        paint(on);
    }
    Gdiplus::BitmapData data;
    Gdiplus::Rect all(0, 0, w, h);
    if (bitmap.LockBits(&all, Gdiplus::ImageLockModeRead, PixelFormat32bppRGB, &data) != Gdiplus::Ok) return;
    for (int y = 0; y < h; ++y) {
        const auto* row = static_cast<const std::uint8_t*>(data.Scan0) + static_cast<std::ptrdiff_t>(y) * data.Stride;
        for (int x = 0; x < w; ++x) (*pixels)[4 * (static_cast<std::size_t>(y) * w + x) + channel] = row[4 * x];
    }
    bitmap.UnlockBits(&data);
}

std::vector<std::uint8_t> Paint(const std::wstring& key, float unit, Art* art) {
    const Gdiplus::Font font(kFont, kTextSize * unit, Gdiplus::FontStyleRegular, Gdiplus::UnitPixel);
    const float before = TextWidth(kBefore, font), name = TextWidth(key.c_str(), font), after = TextWidth(kAfter, font);
    const float edge = kShade * unit, high = kCapHeight * unit, gap = kGap * unit;
    art->capLeft = std::floor(edge + before + gap);
    art->capRight = art->capLeft + std::ceil(std::max(name + 2 * kCapPad * unit, high));
    const int w = static_cast<int>(std::ceil(art->capRight + gap + after + edge));
    const int h = static_cast<int>(std::ceil(high + 2 * edge));
    art->width = static_cast<float>(w);
    art->height = static_cast<float>(h);
    const Gdiplus::SolidBrush white(Gdiplus::Color(255, 255, 255));
    Gdiplus::GraphicsPath body;
    AddRound(&body, art->capLeft, edge, art->capRight - art->capLeft, high, kCapRound * unit);
    std::vector<std::uint8_t> pixels(static_cast<std::size_t>(w) * h * 4);
    Layer(w, h, 0, &pixels, [&](Gdiplus::Graphics& on) {
        const float y = (h - font.GetHeight(&on)) / 2;
        const auto write = [&](const wchar_t* text, float x) {
            on.DrawString(text, -1, &font, Gdiplus::PointF(x, y), Gdiplus::StringFormat::GenericTypographic(), &white);
        };
        write(kBefore, edge);
        write(key.c_str(), art->capLeft + (art->capRight - art->capLeft - name) / 2);
        write(kAfter, art->capRight + gap);
        const Gdiplus::Pen line(Gdiplus::Color(255, 255, 255), kCapLine * unit);
        on.DrawPath(&line, &body);
    });
    Layer(w, h, 1, &pixels, [&](Gdiplus::Graphics& on) { on.FillPath(&white, &body); });
    Layer(w, h, 2, &pixels, [&](Gdiplus::Graphics& on) {
        Gdiplus::GraphicsPath whole;
        AddRound(&whole, 0, 0, static_cast<float>(w), static_cast<float>(h), kCapRound * unit);
        on.FillPath(&white, &whole);
    });
    return pixels;
}

bool Upload(ID3D11Device* device, const std::vector<std::uint8_t>& pixels, Art* art) {
    const D3D11_TEXTURE2D_DESC shape{static_cast<UINT>(art->width), static_cast<UINT>(art->height), 1, 1,
                                     DXGI_FORMAT_R8G8B8A8_UNORM, {1, 0}, D3D11_USAGE_IMMUTABLE,
                                     D3D11_BIND_SHADER_RESOURCE, 0, 0};
    const D3D11_SUBRESOURCE_DATA data{pixels.data(), shape.Width * 4, 0};
    ID3D11Texture2D* texture = nullptr;
    const bool made = SUCCEEDED(device->CreateTexture2D(&shape, &data, &texture)) &&
                      SUCCEEDED(device->CreateShaderResourceView(texture, nullptr, &art->view));
    Drop(texture);
    return made;
}

// The picture for this key at this screen height, painted again only when either changes.
bool ArtFor(ID3D11Device* device, const std::string& key, float screen) {
    if (g_art.key == key && g_art.screen == screen) return g_art.view != nullptr;
    ForgetSkipPrompt();
    g_art.key = key;
    g_art.screen = screen;
    ULONG_PTR token = 0;
    const Gdiplus::GdiplusStartupInput input;
    if (Gdiplus::GdiplusStartup(&token, &input, nullptr) != Gdiplus::Ok) return false;
    const std::vector<std::uint8_t> pixels = Paint(Wide(key), screen / kScreenHeight, &g_art);
    Gdiplus::GdiplusShutdown(token);
    const bool made = Upload(device, pixels, &g_art);
    if (!made) Log("movie: the skip prompt's picture could not be made");
    return made;
}

// ------------------------------------------------------------- the draw

// The shaders, states and constants, made once.
bool Ready(ID3D11Device* device) {
    if (g_depth) return true;
    ID3DBlob* vertex = CompileShader(kShader, "vs", "vs_5_0");
    ID3DBlob* pixel = CompileShader(kShader, "ps", "ps_5_0");
    const D3D11_BUFFER_DESC buffer{sizeof(Constants), D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER, 0, 0, 0};
    const bool made =
        vertex && pixel &&
        SUCCEEDED(device->CreateVertexShader(vertex->GetBufferPointer(), vertex->GetBufferSize(), nullptr, &g_vertex)) &&
        SUCCEEDED(device->CreatePixelShader(pixel->GetBufferPointer(), pixel->GetBufferSize(), nullptr, &g_pixel)) &&
        SUCCEEDED(device->CreateBuffer(&buffer, nullptr, &g_constants)) &&
        MakeDrawStates(device, D3D11_BLEND_ONE, D3D11_BLEND_INV_SRC_ALPHA, &g_blend, &g_raster, &g_depth);
    Drop(vertex);
    Drop(pixel);
    return made;
}

void Lay(ID3D11DeviceContext* context, const Constants& constants) {
    const SavedD3dState saved(context);
    const float factor[4] = {};
    context->UpdateSubresource(g_constants, 0, nullptr, &constants, 0, 0);
    context->IASetInputLayout(nullptr);
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(g_vertex, nullptr, 0);
    context->GSSetShader(nullptr, nullptr, 0);
    context->HSSetShader(nullptr, nullptr, 0);
    context->DSSetShader(nullptr, nullptr, 0);
    context->PSSetShader(g_pixel, nullptr, 0);
    context->PSSetShaderResources(0, 1, &g_art.view);
    context->PSSetConstantBuffers(0, 1, &g_constants);
    context->OMSetBlendState(g_blend, factor, 0xffffffff);
    context->OMSetDepthStencilState(g_depth, 0);
    context->RSSetState(g_raster);
    context->Draw(3, 0);
}

}  // namespace

bool InstallSkipPrompt() {
    g_device = reinterpret_cast<ID3D11Device**>(Resolve("D3D11 device", mw::ids::kD3dDevice, nullptr));
    return g_device != nullptr;
}

void DrawSkipPrompt(const std::string& key, float shown, float filled) {
    ID3D11Device* device = *g_device;
    if (!device || !Ready(device)) return;
    ID3D11DeviceContext* context = nullptr;
    device->GetImmediateContext(&context);
    D3D11_VIEWPORT port{};
    UINT ports = 1;
    context->RSGetViewports(&ports, &port);
    if (ports && port.Height > 0 && ArtFor(device, key, port.Height)) {
        const float edge = kFromEdge * port.Height / kScreenHeight;
        Lay(context, {{std::floor(port.TopLeftX + port.Width - g_art.width - edge),
                       std::floor(port.TopLeftY + port.Height - g_art.height - edge)},
                      {g_art.width, g_art.height}, {g_art.capLeft, g_art.capRight}, shown, filled});
    }
    Drop(context);
}

void ForgetSkipPrompt() {
    Drop(g_art.view);
    g_art = {};
}

}  // namespace tesruntime

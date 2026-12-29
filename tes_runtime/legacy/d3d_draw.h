// Drawing with the game's own D3D11 device from inside one of its frames: a shader from source, and everything a
// full-screen or quad draw changes, put back afterwards.

#pragma once

#include <d3d11.h>
#include <d3dcompiler.h>

#include <cstring>

namespace tesruntime {

template <class T>
void Drop(T*& object) {
    if (object) object->Release();
    object = nullptr;
}

// `entry` of the HLSL `source`; null when Windows' compiler is missing or refuses it.
inline ID3DBlob* CompileShader(const char* source, const char* entry, const char* profile) {
    static const HMODULE compiler = LoadLibraryA("d3dcompiler_47.dll");
    static const auto compile =
        compiler ? reinterpret_cast<pD3DCompile>(GetProcAddress(compiler, "D3DCompile")) : nullptr;
    ID3DBlob* code = nullptr;
    if (compile) compile(source, std::strlen(source), nullptr, nullptr, nullptr, entry, profile, 0, 0, &code, nullptr);
    return code;
}

// The states of a draw laid over the finished picture: `source` and `dest` blend its color, the picture's alpha
// stays, and neither depth nor culling applies.
inline bool MakeDrawStates(ID3D11Device* device, D3D11_BLEND source, D3D11_BLEND dest, ID3D11BlendState** blended,
                           ID3D11RasterizerState** rastered, ID3D11DepthStencilState** depthless) {
    D3D11_BLEND_DESC blend{};
    auto& target = blend.RenderTarget[0];
    target.BlendEnable = TRUE;
    target.SrcBlend = source;
    target.DestBlend = dest;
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
    return SUCCEEDED(device->CreateBlendState(&blend, blended)) &&
           SUCCEEDED(device->CreateRasterizerState(&raster, rastered)) &&
           SUCCEEDED(device->CreateDepthStencilState(&depth, depthless));
}

// What the drawing changes, put back as the engine's renderer left it.
struct SavedD3dState {
    ID3D11DeviceContext* context;
    ID3D11InputLayout* layout = nullptr;
    D3D11_PRIMITIVE_TOPOLOGY topology{};
    ID3D11VertexShader* vertex = nullptr;
    ID3D11GeometryShader* geometry = nullptr;
    ID3D11HullShader* hull = nullptr;
    ID3D11DomainShader* domain = nullptr;
    ID3D11PixelShader* pixel = nullptr;
    ID3D11ShaderResourceView* view = nullptr;
    ID3D11Buffer* constants = nullptr;
    ID3D11BlendState* blend = nullptr;
    float factor[4] = {};
    UINT mask = 0, stencil = 0;
    ID3D11DepthStencilState* depth = nullptr;
    ID3D11RasterizerState* raster = nullptr;

    explicit SavedD3dState(ID3D11DeviceContext* from) : context(from) {
        context->IAGetInputLayout(&layout);
        context->IAGetPrimitiveTopology(&topology);
        context->VSGetShader(&vertex, nullptr, nullptr);
        context->GSGetShader(&geometry, nullptr, nullptr);
        context->HSGetShader(&hull, nullptr, nullptr);
        context->DSGetShader(&domain, nullptr, nullptr);
        context->PSGetShader(&pixel, nullptr, nullptr);
        context->PSGetShaderResources(0, 1, &view);
        context->PSGetConstantBuffers(0, 1, &constants);
        context->OMGetBlendState(&blend, factor, &mask);
        context->OMGetDepthStencilState(&depth, &stencil);
        context->RSGetState(&raster);
    }
    SavedD3dState(const SavedD3dState&) = delete;
    SavedD3dState& operator=(const SavedD3dState&) = delete;

    ~SavedD3dState() {
        context->IASetInputLayout(layout);
        context->IASetPrimitiveTopology(topology);
        context->VSSetShader(vertex, nullptr, 0);
        context->GSSetShader(geometry, nullptr, 0);
        context->HSSetShader(hull, nullptr, 0);
        context->DSSetShader(domain, nullptr, 0);
        context->PSSetShader(pixel, nullptr, 0);
        context->PSSetShaderResources(0, 1, &view);
        context->PSSetConstantBuffers(0, 1, &constants);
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
        Drop(constants);
        Drop(blend);
        Drop(depth);
        Drop(raster);
    }
};

}  // namespace tesruntime

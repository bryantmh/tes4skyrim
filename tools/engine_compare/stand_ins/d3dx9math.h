// Stand-ins for the DirectX 9 helper types and calls the decomp names; no script code reaches them.
#pragma once
#include <d3d9.h>
struct D3DXMATRIX : D3DMATRIX {};
struct D3DXVECTOR4 { float x, y, z, w; };
struct D3DXMACRO { LPCSTR Name, Definition; };
struct ID3DXConstantTable;
struct ID3DXBuffer;
struct ID3DXEffect;
struct ID3DXFont;
struct ID3DXInclude {};
typedef ID3DXConstantTable* LPD3DXCONSTANTTABLE;
enum D3DXINCLUDE_TYPE { D3DXINC_LOCAL };
enum { D3DXIFF_DDS = 4, D3DX_DEFAULT = -1 };
template <class... A> HRESULT D3DXSaveTextureToFileA(A...) { return E_NOTIMPL; }
template <class... A> HRESULT D3DXLoadSurfaceFromSurface(A...) { return E_NOTIMPL; }

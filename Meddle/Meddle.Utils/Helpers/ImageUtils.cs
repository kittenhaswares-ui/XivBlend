using Meddle.Utils.Export;
using Meddle.Utils.Files;
using Microsoft.Extensions.Logging;
using OtterTex;
using SkiaSharp;

namespace Meddle.Utils.Helpers;

public static class ImageUtils
{
    // public static int GetStride(this TexFile.TextureFormat format, int width)
    // {
    //     return format switch
    //     {
    //         TexFile.TextureFormat.BC1_UNORM => (width + 3) / 4 * 8,
    //         TexFile.TextureFormat.BC2_UNORM => (width + 3) / 4 * 16,
    //         TexFile.TextureFormat.BC3_UNORM => (width + 3) / 4 * 16,
    //         TexFile.TextureFormat.BC5_UNORM => width * 2,
    //         TexFile.TextureFormat.BC7_UNORM => (width + 3) / 4 * 16,
    //         _ => width * 4,
    //     };
    // }

    public static TextureResource ToResource(this TexFile file)
    {
        var h = file.Header;
        D3DResourceMiscFlags flags = 0;
        if (h.Type.HasFlag(TexFile.Attribute.TextureTypeCube))
            flags |= D3DResourceMiscFlags.TextureCube;
        return new TextureResource(
            TexFile.GetDxgiFormatFromTextureFormat(h.Format),
            h.Width,
            h.Height,
            h.CalculatedMips,
            h.CalculatedArraySize,
            TexFile.GetTexDimensionFromAttribute(h.Type),
            flags,
            file.TextureBuffer);
    }

    public readonly record struct RgbaImage(int Width, int Height, byte[] Pixels);

    public static byte[] ImageAsPng(this RgbaImage image)
    {
        using var bitmap = new SKBitmap(image.Width, image.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
        image.Pixels.AsSpan().CopyTo(bitmap.GetPixelSpan());
        using var png = bitmap.Encode(SKEncodedImageFormat.Png, 100)
            ?? throw new InvalidDataException("Could not encode texture as PNG.");
        return png.ToArray();
    }

    // public static TexMeta GetTexMeta(TextureResource resource)
    // {
    //     var meta = new TexMeta
    //     {
    //         Width = resource.Width,
    //         Height = resource.Height,
    //         Depth = 1, // 3D textures would have other values, but we're only handling kernelTexture->D3D11Texture2D
    //         MipLevels = resource.MipLevels,
    //         ArraySize = resource.ArraySize,
    //         Format = resource.Format,
    //         Dimension = resource.Dimension,
    //         MiscFlags = resource.MiscFlags.HasFlag(D3DResourceMiscFlags.TextureCube) ? D3DResourceMiscFlags.TextureCube : 0,
    //         MiscFlags2 = 0,
    //     };
    //     
    //     return meta;
    // }

    public static TexMeta GetTexMeta(TexFile tex)
    {
        D3DResourceMiscFlags miscFlags = 0;
        if (tex.Header.Type == TexFile.Attribute.TextureTypeCube)
        {
            miscFlags = D3DResourceMiscFlags.TextureCube;
        }

        var meta = new TexMeta
        {
            Width = tex.Header.Width,
            Height = tex.Header.Height,
            Depth = tex.Header.Depth,
            MipLevels = tex.Header.CalculatedMips,
            ArraySize = tex.Header.CalculatedArraySize,
            Format = TexFile.GetDxgiFormatFromTextureFormat(tex.Header.Format),
            Dimension = TexFile.GetTexDimensionFromAttribute(tex.Header.Type),
            MiscFlags = miscFlags,
            MiscFlags2 = 0,
        };

        return meta;
    }

    private static unsafe void CopyPixels(ScratchImage image, ReadOnlySpan<byte> source)
    {
        // OtterTex exposes the freshly allocated native buffer as read-only.
        var pixels = image.Pixels;
        fixed (byte* data = pixels)
            source.CopyTo(new Span<byte>(data, pixels.Length));
        GC.KeepAlive(image);
    }

    public static RgbaImage GetTexData(TexFile tex, int arrayLevel, int mipLevel, int slice)
    {
        var meta = GetTexMeta(tex);
        ReadOnlySpan<byte> source = tex.TextureBuffer;
        if (tex.Header.Type is TexFile.Attribute.TextureType2DArray or TexFile.Attribute.TextureTypeCube)
        {
            // Game arrays and cube maps store their slices in a different order than DirectXTex.
            source = tex.SliceSpan(mipLevel, arrayLevel, out _, out var width, out var height);
            meta.Width = width;
            meta.Height = height;
            meta.ArraySize = 1;
            meta.MipLevels = 1;
            meta.MiscFlags = 0;
            mipLevel = slice = 0;
        }

        using var image = ScratchImage.Initialize(meta);
        CopyPixels(image, source);
        var result = image.GetRGBA(out var rgba);
        using (rgba)
        {
            result.ThrowIfError();
            // OtterTex.Image only borrows a pointer into rgba. Copy before disposing it.
            var img = rgba.GetImage(mipLevel, 0, slice);
            if (img.Format != DXGIFormat.R8G8B8A8UNorm)
                throw new InvalidDataException("Expected an RGBA texture.");
            return new RgbaImage(img.Width, img.Height, img.Span.ToArray());
        }
    }

    public static byte[] GetRawRgbaData(TexFile tex, int arrayLevel, int mipLevel, int slice)
        => GetTexData(tex, arrayLevel, mipLevel, slice).Pixels;

    // public static unsafe SkTexture ToTexture(this Image img, Vector2? resize = null)
    // {
    //     if (img.Format != DXGIFormat.R8G8B8A8UNorm)
    //         throw new ArgumentException("Image must be in RGBA format.", nameof(img));
    //     // assume RGBA
    //     var data = img.Span;
    //     var bitmap = new SKBitmap(img.Width, img.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
    //     fixed (byte* ptr = data)
    //     {
    //         bitmap.InstallPixels(new SKImageInfo(img.Width, img.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul), (IntPtr)ptr, img.Width * 4);
    //     }
    //     
    //     if (resize != null)
    //     {
    //         bitmap = bitmap.Resize(new SKImageInfo((int)resize.Value.X, (int)resize.Value.Y, SKColorType.Rgba8888, SKAlphaType.Unpremul),
    //                                new SKSamplingOptions(SKCubicResampler.Mitchell));
    //     }
    //     
    //     return new SkTexture(bitmap);
    // }
    //
    // public static SkTexture ToTexture(this TextureResource resource, Vector2 size)
    // {
    //     if (resource.Width == (int)size.X && resource.Height == (int)size.Y)
    //     {
    //         return resource.ToTexture();
    //     }
    //     
    //     var bitmap = resource.ToBitmap();
    //     bitmap = bitmap.Resize(new SKImageInfo((int)size.X, (int)size.Y, SKColorType.Rgba8888, SKAlphaType.Unpremul), 
    //                            new SKSamplingOptions(SKCubicResampler.Mitchell));
    //     return new SkTexture(bitmap);
    // }

    public static SkTexture ToTexture(this TextureResource resource, (int width, int height)? resize = null)
    {
        using var bitmap = resource.ToBitmap();
        if (resize is not { } size)
            return new SkTexture(bitmap);

        using var resized = bitmap.Resize(
            new SKImageInfo(size.width, size.height, SKColorType.Rgba8888, SKAlphaType.Unpremul),
            new SKSamplingOptions(SKCubicResampler.Mitchell))
            ?? throw new InvalidDataException("Could not resize texture.");
        return new SkTexture(resized);
    }

    public static SKBitmap ToBitmap(this TextureResource resource)
    {
        using var image = ScratchImage.Initialize(FromResource(resource));
        var pixels = image.Pixels;
        if (resource.Data.Length > pixels.Length)
        {
            Global.Logger.LogDebug("Data too large for scratch image. {Length} > {Length2} " +
                                   "{Width}x{Height} {Format}\nTrimmed to fit.",
                                   resource.Data.Length, pixels.Length, resource.Width,
                                   resource.Height, resource.Format);
        }
        CopyPixels(image, resource.Data.AsSpan(0, Math.Min(resource.Data.Length, pixels.Length)));

        var result = image.GetRGBA(out var rgba);
        using (rgba)
        {
            result.ThrowIfError();
            var img = rgba.GetImage(0, 0, 0);
            if (img.Format != DXGIFormat.R8G8B8A8UNorm)
                throw new ArgumentException("Image must be in RGBA format.", nameof(resource));

            var bitmap = new SKBitmap(img.Width, img.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
            try
            {
                img.Span.CopyTo(bitmap.GetPixelSpan());
                return bitmap;
            }
            catch
            {
                bitmap.Dispose();
                throw;
            }
        }
    }

    public static TexMeta FromResource(TextureResource resource)
    {
        var meta = new TexMeta
        {
            Height = (int)resource.Height,
            Width = (int)resource.Width,
            Depth = 1, // 3D textures would have other values, but we're only handling kernelTexture->D3D11Texture2D
            MipLevels = (int)resource.MipLevels,
            ArraySize = (int)resource.ArraySize,
            Format = resource.Format,
            Dimension = resource.Dimension,
            MiscFlags = resource.MiscFlags.HasFlag(D3DResourceMiscFlags.TextureCube) ? D3DResourceMiscFlags.TextureCube : 0,
            MiscFlags2 = 0,
        };
        
        return meta;
    }
    
    public static byte[] AdjustStride(int oldStride, int newStride, int height, byte[] data)
    {
        if (data.Length != oldStride * height)
            throw new ArgumentException("Data length must match stride * height.", nameof(data));

        if (oldStride == newStride)
            return data;
        if (oldStride < newStride)
            throw new ArgumentException("New stride must be smaller than old stride.", nameof(newStride));

        var newData = new byte[newStride * height];
        for (var y = 0; y < height; ++y)
            Buffer.BlockCopy(data, y * oldStride, newData, y * newStride, newStride);
        return newData;
    }
}

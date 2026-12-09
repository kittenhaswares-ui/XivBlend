using System.Runtime.InteropServices;
using Meddle.Utils.Files;
using Meddle.Utils.Helpers;
using SkiaSharp;

internal static class TextureLifetimeTests
{
    public static void Run()
    {
        // Decode concurrent character and array textures while the native owners are finalized.
        var body = Fixture(TexFile.Attribute.TextureType2D, 1);
        var array = Fixture(TexFile.Attribute.TextureType2DArray, 2);
        var cube = Fixture(TexFile.Attribute.TextureTypeCube, 6);
        Parallel.For(0, 24, new ParallelOptions { MaxDegreeOfParallelism = 3 }, i =>
        {
            var texture = body.ToResource().ToTexture();
            var resized = body.ToResource().ToTexture((64, 64));
            var image = ImageUtils.GetTexData(i % 2 == 0 ? array : cube, 1, 0, 0);
            if (i % 3 == 0)
            {
                GC.Collect();
                GC.WaitForPendingFinalizers();
            }
            var png = image.ImageAsPng();
            if (i % 3 == 1)
            {
                GC.Collect();
                GC.WaitForPendingFinalizers();
            }
            using var decoded = SKBitmap.Decode(png);
            if (texture[255, 255] != new SKColor(30, 20, 10)
                || resized[32, 32] != new SKColor(30, 20, 10)
                || decoded.GetPixel(255, 255) != new SKColor(31, 20, 10))
                throw new Exception("Texture data changed across native buffer disposal.");
        });
    }

    private static TexFile Fixture(TexFile.Attribute type, byte layers)
    {
        var header = new TexFile.TexHeader
        {
            Type = type, Format = TexFile.TextureFormat.B8G8R8A8_UNORM,
            Width = 256, Height = 256, Depth = 1, MipLevels = 1, ArraySize = layers,
        };
        const int stride = 256 * 256 * 4;
        var bytes = new byte[80 + layers * stride];
        MemoryMarshal.Write(bytes, in header);
        bytes[28] = 80; // OffsetToSurface[0]
        for (var layer = 0; layer < layers; layer++)
        {
            var pixels = MemoryMarshal.Cast<byte, uint>(bytes.AsSpan(80 + layer * stride, stride));
            pixels.Fill(0xff1e140aU + ((uint)layer << 16));
        }
        return new TexFile(bytes);
    }
}

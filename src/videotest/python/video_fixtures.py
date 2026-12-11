"""The video suite's clips (Done/QuickView006.md): `python build.py test-video` downloads them into
target/video-fixtures and verifies each by SHA-256. They are never committed."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIRECTORY = ROOT / 'target' / 'video-fixtures'
# Chromium's media test data (BSD license) at a fixed commit; provenance in its media/test/data/README.md.
CHROMIUM = 'https://raw.githubusercontent.com/chromium/chromium/d91e900f5d57d3b2b2e4b18ad1e1b1b70b54cf13/media/test/data/'
# Big Buck Bunny (Blender Foundation, CC BY 3.0), as encoded by test-videos.co.uk.
BUNNY = 'https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/'

# (file name, URL folder, SHA-256, Store extension the clip needs beyond Windows' own decoders, or '')
RECIPE = (
	('bear-1280x720.mp4', CHROMIUM, 'bcb75d3db0a1a5056f4cd5c770ceccdb4cae920f21abb8139b29cd9ad39e3857', ''),
	('bear_silent.mp4', CHROMIUM, 'b481b7037c446f6bebfba392963e401c1cf6ef7847ee50b3bcf7c0a502505c2a', ''),
	('bear-1280x720.ts', CHROMIUM, '9a9ea4fd30e520f7a3ae55511985920f85ba4f04f56f9c7bde0ad2978bed26b7', ''),
	('bear_rotate_90.mp4', CHROMIUM, '433e32570d5b2960a2045924c0fa8f54bd479461c0881cdac65379aed3f42060', ''),
	('bear-1280x720-hevc.mp4', CHROMIUM, '7420b22867567661cc1e76223d45453825c3ae787fbda615d85ae69dd3138226',
		'HEVC Video Extensions'),
	('bear-vp9-opus.webm', CHROMIUM, 'c7fd18fbb644ca6f49c56cf386e679c0290e79cd50234ddfed9945f71bf07deb',
		'VP9 Video Extensions and Web Media Extensions'),
	('bear-av1.mp4', CHROMIUM, '2081972026e679775013102a63280331d8fae236dc8efef4ce4878a822cf4501', 'AV1 Video Extension'),
	('bear.avi', CHROMIUM, '3a2a06920897a72324a6d4f2b4770219870bb9b6b8ac201fb24846024e396239', ''),
	('bear-opus.mp4', CHROMIUM, '0785dee6629c9db681867f172f6ab46bd4156d070b4f71b5b52a0969997fa55a',
		'Web Media Extensions'),
	('Big_Buck_Bunny_1080_10s_1MB.mp4', BUNNY, '38d763af0161e28145e6300d9a5b3b1e4a387ed8f6c4ba7ac1a5f2948d8fac51', '')
)


def path(name):
	result = DIRECTORY / name
	if not result.is_file():
		raise AssertionError('%s is missing: run `python build.py test-video`, which downloads the clips.' % result)
	return result


def extension(name):
	return next((needs for clip, folder, digest, needs in RECIPE if clip == name), '')

"""PlotTest 的静态 provider 注册表。"""
from testProviders import TEXT_PROVIDERS as BASE_PROVIDERS
import ScipySpecialTest
import ScipyStatsTest

PROVIDERS = BASE_PROVIDERS + (ScipySpecialTest, ScipyStatsTest)

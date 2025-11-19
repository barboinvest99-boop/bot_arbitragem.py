import ccxt
import time
import logging
from typing import Dict, List, Tuple, Optional
from datetime import datetime

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TriangularArbitrageBot:
    """
    Bot de Arbitragem Triangular para Criptomoedas
    
    Exemplo de arbitragem triangular:
    BTC -> ETH -> USDT -> BTC
    """
    
    def __init__(self, exchange_id: str = 'binance', api_key: str = '', 
                 api_secret: str = '', testnet: bool = True):
        """
        Inicializa o bot de arbitragem
        
        Args:
            exchange_id: ID da exchange (binance, kraken, etc)
            api_key: Chave da API
            api_secret: Secret da API
            testnet: Se True, usa testnet (recomendado para testes)
        """
        self.exchange_id = exchange_id
        self.testnet = testnet
        
        # Inicializa a exchange
        exchange_class = getattr(ccxt, exchange_id)
        self.exchange = exchange_class({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'}
        })
        
        if testnet and hasattr(self.exchange, 'set_sandbox_mode'):
            self.exchange.set_sandbox_mode(True)
            logger.info("Modo TESTNET ativado")
        
        # Parâmetros de trading
        self.min_profit_percentage = 0.5  # Lucro mínimo de 0.5%
        self.trade_amount = 100  # Valor em USDT para cada operação
        self.max_slippage = 0.2  # Slippage máximo permitido
        
        # Cache de mercados
        self.markets = {}
        self.triangular_pairs = []
        
    def load_markets(self):
        """Carrega os mercados disponíveis na exchange"""
        try:
            self.markets = self.exchange.load_markets()
            logger.info(f"Carregados {len(self.markets)} mercados")
            return True
        except Exception as e:
            logger.error(f"Erro ao carregar mercados: {e}")
            return False
    
    def find_triangular_pairs(self, base_currency: str = 'USDT') -> List[Tuple]:
        """
        Encontra todos os pares possíveis para arbitragem triangular
        
        Args:
            base_currency: Moeda base (ex: USDT, BTC)
            
        Returns:
            Lista de tuplas com os pares triangulares
        """
        triangular_pairs = []
        
        # Encontra todos os pares com a moeda base
        base_pairs = [symbol for symbol in self.markets.keys() 
                     if base_currency in symbol and self.markets[symbol]['active']]
        
        for pair1 in base_pairs:
            # Par 1: BASE/QUOTE (ex: BTC/USDT)
            if pair1.endswith(f'/{base_currency}'):
                coin1 = pair1.split('/')[0]
                
                # Procura pares intermediários
                for pair2 in base_pairs:
                    if pair2.startswith(f'{coin1}/') and pair2 != pair1:
                        coin2 = pair2.split('/')[1]
                        
                        # Procura o par de fechamento
                        pair3 = f'{coin2}/{base_currency}'
                        if pair3 in self.markets and self.markets[pair3]['active']:
                            triangular_pairs.append((pair1, pair2, pair3))
        
        self.triangular_pairs = triangular_pairs
        logger.info(f"Encontrados {len(triangular_pairs)} pares triangulares")
        return triangular_pairs
    
    def get_orderbook(self, symbol: str, limit: int = 5) -> Optional[Dict]:
        """Obtém o orderbook de um par"""
        try:
            orderbook = self.exchange.fetch_order_book(symbol, limit)
            return orderbook
        except Exception as e:
            logger.error(f"Erro ao obter orderbook de {symbol}: {e}")
            return None
    
    def calculate_arbitrage_opportunity(self, pair1: str, pair2: str, 
                                       pair3: str, amount: float) -> Dict:
        """
        Calcula a oportunidade de arbitragem triangular
        
        Exemplo:
        1. Comprar BTC com USDT (BTC/USDT)
        2. Comprar ETH com BTC (ETH/BTC)
        3. Vender ETH por USDT (ETH/USDT)
        
        Returns:
            Dicionário com detalhes da oportunidade
        """
        try:
            # Obtém orderbooks
            ob1 = self.get_orderbook(pair1)
            ob2 = self.get_orderbook(pair2)
            ob3 = self.get_orderbook(pair3)
            
            if not all([ob1, ob2, ob3]):
                return {'profit_percentage': 0, 'executable': False}
            
            # Preços de execução (considerando slippage)
            ask1 = ob1['asks'][0][0] if ob1['asks'] else 0
            ask2 = ob2['asks'][0][0] if ob2['asks'] else 0
            bid3 = ob3['bids'][0][0] if ob3['bids'] else 0
            
            if ask1 == 0 or ask2 == 0 or bid3 == 0:
                return {'profit_percentage': 0, 'executable': False}
            
            # Calcula a sequência de trades
            # 1. Comprar coin1 com base_currency
            coin1_amount = amount / ask1
            
            # 2. Comprar coin2 com coin1
            coin2_amount = coin1_amount / ask2
            
            # 3. Vender coin2 por base_currency
            final_amount = coin2_amount * bid3
            
            # Calcula taxas (assumindo 0.1% por trade)
            fee_rate = 0.001
            total_fees = amount * fee_rate * 3
            
            # Lucro líquido
            net_profit = final_amount - amount - total_fees
            profit_percentage = (net_profit / amount) * 100
            
            return {
                'pair1': pair1,
                'pair2': pair2,
                'pair3': pair3,
                'initial_amount': amount,
                'final_amount': final_amount,
                'net_profit': net_profit,
                'profit_percentage': profit_percentage,
                'executable': profit_percentage > self.min_profit_percentage,
                'prices': {
                    'ask1': ask1,
                    'ask2': ask2,
                    'bid3': bid3
                },
                'amounts': {
                    'coin1': coin1_amount,
                    'coin2': coin2_amount
                }
            }
            
        except Exception as e:
            logger.error(f"Erro ao calcular arbitragem: {e}")
            return {'profit_percentage': 0, 'executable': False}
    
    def execute_arbitrage(self, opportunity: Dict) -> bool:
        """
        Executa a arbitragem triangular
        
        ATENÇÃO: Esta função executa trades reais!
        """
        if not opportunity['executable']:
            logger.warning("Oportunidade não é executável")
            return False
        
        try:
            logger.info(f"🚀 EXECUTANDO ARBITRAGEM")
            logger.info(f"Lucro esperado: {opportunity['profit_percentage']:.2f}%")
            
            # Trade 1: Comprar coin1
            logger.info(f"Trade 1: Comprando {opportunity['pair1']}")
            order1 = self.exchange.create_market_buy_order(
                opportunity['pair1'],
                opportunity['amounts']['coin1']
            )
            logger.info(f"✓ Order 1 executada: {order1['id']}")
            
            # Trade 2: Comprar coin2
            logger.info(f"Trade 2: Comprando {opportunity['pair2']}")
            order2 = self.exchange.create_market_buy_order(
                opportunity['pair2'],
                opportunity['amounts']['coin2']
            )
            logger.info(f"✓ Order 2 executada: {order2['id']}")
            
            # Trade 3: Vender coin2
            logger.info(f"Trade 3: Vendendo {opportunity['pair3']}")
            order3 = self.exchange.create_market_sell_order(
                opportunity['pair3'],
                opportunity['amounts']['coin2']
            )
            logger.info(f"✓ Order 3 executada: {order3['id']}")
            
            logger.info("✅ ARBITRAGEM COMPLETADA COM SUCESSO!")
            return True
            
        except Exception as e:
            logger.error(f"❌ Erro ao executar arbitragem: {e}")
            return False
    
    def scan_opportunities(self, base_currency: str = 'USDT') -> List[Dict]:
        """Escaneia todas as oportunidades de arbitragem"""
        opportunities = []
        
        logger.info(f"Escaneando oportunidades com {base_currency}...")
        
        for pair1, pair2, pair3 in self.triangular_pairs:
            opportunity = self.calculate_arbitrage_opportunity(
                pair1, pair2, pair3, self.trade_amount
            )
            
            if opportunity['executable']:
                opportunities.append(opportunity)
                logger.info(f"💰 OPORTUNIDADE ENCONTRADA!")
                logger.info(f"   Rota: {pair1} -> {pair2} -> {pair3}")
                logger.info(f"   Lucro: {opportunity['profit_percentage']:.2f}%")
        
        return opportunities
    
    def run(self, base_currency: str = 'USDT', auto_execute: bool = False,
            scan_interval: int = 5):
        """
        Executa o bot continuamente
        
        Args:
            base_currency: Moeda base para arbitragem
            auto_execute: Se True, executa trades automaticamente
            scan_interval: Intervalo entre scans em segundos
        """
        logger.info("🤖 Iniciando Bot de Arbitragem Triangular")
        logger.info(f"Exchange: {self.exchange_id}")
        logger.info(f"Moeda base: {base_currency}")
        logger.info(f"Lucro mínimo: {self.min_profit_percentage}%")
        logger.info(f"Auto-execução: {'SIM' if auto_execute else 'NÃO'}")
        
        # Carrega mercados
        if not self.load_markets():
            logger.error("Falha ao carregar mercados. Encerrando.")
            return
        
        # Encontra pares triangulares
        self.find_triangular_pairs(base_currency)
        
        if not self.triangular_pairs:
            logger.error("Nenhum par triangular encontrado. Encerrando.")
            return
        
        logger.info(f"Monitorando {len(self.triangular_pairs)} rotas...")
        logger.info("Pressione Ctrl+C para parar\n")
        
        try:
            while True:
                opportunities = self.scan_opportunities(base_currency)
                
                if opportunities:
                    # Ordena por lucro
                    opportunities.sort(key=lambda x: x['profit_percentage'], 
                                     reverse=True)
                    
                    best = opportunities[0]
                    
                    if auto_execute:
                        self.execute_arbitrage(best)
                    else:
                        logger.info("⚠️  Auto-execução desativada. "
                                  "Defina auto_execute=True para executar.")
                else:
                    logger.info("Nenhuma oportunidade encontrada neste scan.")
                
                time.sleep(scan_interval)
                
        except KeyboardInterrupt:
            logger.info("\n🛑 Bot encerrado pelo usuário")


# Exemplo de uso
if __name__ == "__main__":
    # CONFIGURAÇÃO
    # Substitua com suas credenciais da API
    API_KEY = 'oKdsm1giZyePwJ7vVIl0XlAPKaqbqCrhJQvoBLPeOlyJbm9Pk79t43h4NlhLWZG3'
    API_SECRET = 'bABWPrQQQ7IYroKtNy9Wfc3DmA5abatbiX2RfSDoG4t7UVOQURueZw24rFeitMsm'
    
    # Inicializa o bot
    bot = TriangularArbitrageBot(
        exchange_id='binance',
        api_key=API_KEY,
        api_secret=API_SECRET,
        testnet=True  # SEMPRE use testnet primeiro!
    )
    
    # Configurações do bot
    bot.min_profit_percentage = 0.5  # Lucro mínimo de 0.5%
    bot.trade_amount = 20  # Valor em USDT por operação
    
    # Executa o bot
    # ATENÇÃO: auto_execute=True irá executar trades reais!
    bot.run(
        base_currency='USDT',
        auto_execute=False,  # Mude para True para executar automaticamente
        scan_interval=5  # Escaneia a cada 5 segundos
    )
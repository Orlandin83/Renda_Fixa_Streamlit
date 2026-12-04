import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / 'streamlitrendafixa.py')
CSV = 'PREFIXADOS;0,12;0;0;0;1;1\nIPCA;0,06;0;0;0;1;1'


class SimuladorTest(unittest.TestCase):
    def setUp(self):
        # Streamlit 1.48.1 AppTest cannot serialize this single-select control.
        # Navigation has separate tests; keep simulator tests on its own page.
        navigation = patch('streamlit.segmented_control', return_value='Simulador de títulos')
        navigation.start()
        self.addCleanup(navigation.stop)

    def test_annualized_returns_all_modalities(self):
        with patch('requests.post', return_value=Mock(text=CSV)):
            for modalidade in ('% do CDI', 'CDI + Taxa Fixa', 'Taxa Pré-fixada', 'IPCA + Taxa Fixa'):
                for regime in ('Isento', 'Tributado'):
                    with self.subTest(modalidade=modalidade, regime=regime):
                        app = AppTest.from_file(APP).run()
                        app.selectbox(key='escolha_1_1').select(modalidade).run()
                        app.number_input(key='prazo_1_1').set_value(504).run()
                        app.selectbox(key='tipo_titulo_1_1').select(regime).run()
                        if modalidade != 'IPCA + Taxa Fixa':
                            app.number_input(key='taxa_1_1').set_value(100.0 if modalidade == '% do CDI' else 12.0).run()
                        app.button[0].click().run()
                        self.assertFalse(app.exception)
                        self.assertFalse(app.error)
                        metrics = {m.label: m.value for m in app.metric}
                        anual_bruto = (1.12 if modalidade in ('% do CDI', 'Taxa Pré-fixada', 'IPCA + Taxa Fixa') else 1.12 ** 2) - 1
                        bruto = (1 + anual_bruto) ** 2 - 1
                        liquido = bruto * (0.85 if regime == 'Tributado' else 1)
                        anual_liquido = (1 + liquido) ** 0.5 - 1
                        self.assertEqual(metrics['Retorno Bruto'], f'{bruto * 100:.2f}% a.p.')
                        self.assertEqual(metrics['Retorno Líquido'], f'{liquido * 100:.2f}% a.p.')
                        self.assertEqual(metrics['Retorno Bruto Anualizado'], f'{anual_bruto * 100:.2f}% a.a.')
                        self.assertEqual(metrics['Retorno Líquido Anualizado'], f'{anual_liquido * 100:.2f}% a.a.')
                        self.assertEqual(metrics['% do DI (bruto)'], f'{((1 + anual_bruto) ** (1 / 252) - 1) / (1.12 ** (1 / 252) - 1) * 100:.2f}%')
                        self.assertEqual(metrics['% do DI (líquido)'], f'{((1 + anual_liquido) ** (1 / 252) - 1) / (1.12 ** (1 / 252) - 1) * 100:.2f}%')

    def test_ipca_and_sessions(self):
        with patch('requests.post', return_value=Mock(text=CSV)):
            app = AppTest.from_file(APP).run()
            app.selectbox(key='escolha_1_1').select('IPCA + Taxa Fixa').run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            metrics = {m.label: m.value for m in app.metric}
            self.assertEqual(metrics['Rendimento DI'], '12.00%')
            self.assertEqual(metrics['% do DI (bruto)'], '100.00%')
            app.number_input(key='taxa_1_ipca_1').set_value(8.0).run()
            app.button[0].click().run()
            metrics = {m.label: m.value for m in app.metric}
            expected = ((1.12 / 1.06 * 1.08) ** (1 / 252) - 1) / (1.12 ** (1 / 252) - 1) * 100
            self.assertEqual(metrics['% do DI (bruto)'], f'{expected:.2f}%')
            self.assertEqual(metrics['Rendimento DI'], '12.00%')
            other = AppTest.from_file(APP).run()
            other.radio(key='modo_analise').set_value('Comparar dois títulos').run()
            other.selectbox(key='escolha_2_2').select('IPCA + Taxa Fixa').run()
            other.button[0].click().run()
            self.assertFalse(other.exception)
            self.assertFalse(any("simulações feitas" in c.value or "Contador" in c.value for c in other.caption))

    def test_percentual_cdi_diario_730_dias(self):
        with patch('requests.post', return_value=Mock(text=CSV)):
            for percentual in (90.5, 100.0, 110.0, 1.0):
                for regime in ('Isento', 'Tributado'):
                    with self.subTest(percentual=percentual, regime=regime):
                        app = AppTest.from_file(APP).run()
                        app.number_input(key='prazo_1_1').set_value(730).run()
                        app.number_input(key='taxa_1_1').set_value(percentual).run()
                        app.selectbox(key='tipo_titulo_1_1').select(regime).run()
                        app.button[0].click().run()
                        self.assertFalse(app.exception)
                        self.assertFalse(app.error)
                        metrics = {m.label: m.value for m in app.metric}
                        di_diario = 1.12 ** (1 / 252) - 1
                        retorno = (1 + di_diario * percentual / 100) ** 730 - 1
                        liquido = retorno * (0.85 if regime == 'Tributado' else 1)
                        equivalente_liquido = ((1 + liquido) ** (1 / 730) - 1) / di_diario * 100
                        self.assertEqual(metrics['% do DI (bruto)'], f'{percentual:.2f}%')
                        self.assertEqual(metrics['% do DI (líquido)'], f'{equivalente_liquido:.2f}%')
                        self.assertEqual(metrics['Retorno Bruto'], f'{retorno * 100:.2f}% a.p.')
                        self.assertEqual(metrics['Retorno Líquido'], f'{liquido * 100:.2f}% a.p.')

    def test_segundo_titulo_prefixado(self):
        csv = CSV.replace('0,12', '0,1403')
        with patch('requests.post', return_value=Mock(text=csv)):
            app = AppTest.from_file(APP).run()
            app.radio(key='modo_analise').set_value('Comparar dois títulos').run()
            app.number_input(key='prazo_2_2').set_value(730).run()
            app.selectbox(key='tipo_titulo_2_2').select('Tributado').run()
            app.number_input(key='taxa_2_2').set_value(14.0).run()
            app.button[0].click().run()
            self.assertEqual([m.value for m in app.metric if m.label == '% do DI (bruto)'][-1], '14.00%')
            app.selectbox(key='escolha_2_2').select('Taxa Pré-fixada').run()
            # Re-enter the rate after the input label changes with the modality.
            app.number_input(key='taxa_2_2').set_value(14.0).run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            metrics = {m.label: m.value for m in app.metric}
            self.assertEqual(metrics['Modalidade'], 'Taxa Pré-fixada')
            self.assertEqual(metrics['Retorno Bruto'], '46.17% a.p.')
            self.assertEqual(metrics['Retorno Líquido'], '39.24% a.p.')
            self.assertEqual(metrics['Retorno Bruto Anualizado'], '14.00% a.a.')
            self.assertEqual(metrics['% do DI (bruto)'], '99.80%')
            self.assertEqual(metrics['% do DI (líquido)'], '87.04%')

    def test_failure_shows_error(self):
        with patch('requests.post', side_effect=RuntimeError('falha de teste')):
            app = AppTest.from_file(APP).run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)

    def test_zero_reference(self):
        with patch('requests.post', return_value=Mock(text=CSV.replace('0,12', '0'))):
            app = AppTest.from_file(APP).run()
            app.selectbox(key='escolha_1_1').select('IPCA + Taxa Fixa').run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            metrics = {m.label: m.value for m in app.metric}
            self.assertEqual(metrics['% do DI (bruto)'], 'N/D')
            self.assertEqual(metrics['% do DI (líquido)'], 'N/D')


if __name__ == '__main__':
    unittest.main()

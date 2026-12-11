import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
django.setup()

from decimal import Decimal
from django.utils import timezone
from apps.core.models import User
from apps.customers.models import Customer
from apps.catalog.models import Category, Product, OptionGroup, OptionValue
from apps.inventory.models import Ingredient, Recipe, RecipeIngredient
from apps.finance.models import FinanceCategory, Expense, OtherIncome
from apps.orders.models import Order, OrderItem, ShippingConfig
from apps.production.models import ProductionDay, ProductionTask

# Create demo admin user
if not User.objects.filter(email='admin@francakes.demo').exists():
    User.objects.create_superuser(email='admin@francakes.demo', password='AdminDemo123!', name='Admin Demo')
    print('Created superuser: admin@francakes.demo / AdminDemo123!')
else:
    print('Superuser already exists')

# Categories
cat_bolo, _ = Category.objects.get_or_create(slug='bolos', defaults={'name':'Bolos', 'is_active':True, 'position':1, 'show_in_home':True})
cat_doces, _ = Category.objects.get_or_create(slug='doces', defaults={'name':'Doces', 'is_active':True, 'position':2, 'show_in_home':True})

# Products
p1, _ = Product.objects.update_or_create(slug='bolo-chocolate', defaults={
    'name':'Bolo de Chocolate', 'category':cat_bolo, 'price':Decimal('85.00'),
    'short_description':'Bolo de chocolate artesanal, perfeito para festas.', 'is_available':True, 'is_featured':True, 'lead_time_days':2,
    'description':'Bolo de chocolate fofinho com recheio cremoso. Personalize do seu jeito!'
})
p2, _ = Product.objects.update_or_create(slug='brigadeiro-gourmet', defaults={
    'name':'Brigadeiro Gourmet (cx 12)', 'category':cat_doces, 'price':Decimal('45.00'),
    'short_description':'Caixa com 12 brigadeiros gourmet', 'is_available':True, 'is_featured':True, 'lead_time_days':1
})
p3, _ = Product.objects.update_or_create(slug='torta-limao', defaults={
    'name':'Torta de Limão', 'category':cat_bolo, 'price':Decimal('95.00'),
    'short_description':'Torta de limão com merengue', 'is_available':True, 'is_featured':False, 'lead_time_days':2
})

# Option groups for cake personalization
def ensure_option_group(slug, name, help_text='', required=True, multi=False, pos=0):
    g, _ = OptionGroup.objects.get_or_create(slug=slug, defaults={'name':name,'help_text':help_text,'is_required':required,'allows_multiple':multi,'position':pos})
    return g

g_formato = ensure_option_group('formato', 'Formato', 'Escolha o formato do bolo', True, False, 1)
g_tamanho = ensure_option_group('tamanho-pessoas', 'Tamanho (quantas pessoas)', 'Defina o tamanho', True, False, 2)
g_massa = ensure_option_group('tipo-massa', 'Tipo de massa', 'Escolha a massa', True, False, 3)
g_recheio = ensure_option_group('recheio', 'Sabor do recheio', 'Escolha até 2 sabores (demo)', True, True, 4)
g_cobertura = ensure_option_group('cobertura', 'Cobertura', 'Escolha a cobertura', True, False, 5)
g_cor = ensure_option_group('cores', 'Cor/tema de cor', 'Cor principal da decoração', False, False, 6)
g_topper = ensure_option_group('topper', 'Topper', 'Topo decorativo', False, False, 7)
g_extra = ensure_option_group('extras', 'Flores e confeitos', 'Adicionais decorativos', False, True, 8)

# Values
def ensure_value(group, name, delta=Decimal('0.00'), pos=0):
    OptionValue.objects.get_or_create(group=group, name=name, defaults={'price_delta':delta,'is_available':True,'position':pos})

# Formato
ensure_value(g_formato, 'Redondo', Decimal('0.00'), 1)
ensure_value(g_formato, 'Quadrado', Decimal('5.00'), 2)
ensure_value(g_formato, 'Coração', Decimal('15.00'), 3)
# Tamanho
ensure_value(g_tamanho, '10-15 pessoas', Decimal('0.00'), 1)
ensure_value(g_tamanho, '20-25 pessoas', Decimal('30.00'), 2)
ensure_value(g_tamanho, '30-40 pessoas', Decimal('60.00'), 3)
# Massa
ensure_value(g_massa, 'Chocolate', Decimal('0.00'), 1)
ensure_value(g_massa, 'Baunilha', Decimal('0.00'), 2)
ensure_value(g_massa, 'Red velvet', Decimal('10.00'), 3)
# Recheio
ensure_value(g_recheio, 'Brigadeiro', Decimal('0.00'), 1)
ensure_value(g_recheio, 'Doce de leite', Decimal('0.00'), 2)
ensure_value(g_recheio, 'Ninho com morango', Decimal('8.00'), 3)
ensure_value(g_recheio, 'Ganache meio amargo', Decimal('6.00'), 4)
# Cobertura
ensure_value(g_cobertura, 'Chantininho', Decimal('0.00'), 1)
ensure_value(g_cobertura, 'Ganache', Decimal('5.00'), 2)
ensure_value(g_cobertura, 'Pasta americana', Decimal('20.00'), 3)
# Cor
ensure_value(g_cor, 'Rosa', Decimal('0.00'), 1)
ensure_value(g_cor, 'Branco/Dourado', Decimal('0.00'), 2)
ensure_value(g_cor, 'Azul', Decimal('0.00'), 3)
ensure_value(g_cor, 'Colorido', Decimal('5.00'), 4)
# Topper
ensure_value(g_topper, 'Sem topper', Decimal('0.00'), 1)
ensure_value(g_topper, 'Topper simples', Decimal('10.00'), 2)
ensure_value(g_topper, 'Topper personalizado', Decimal('25.00'), 3)
# Extras
ensure_value(g_extra, 'Flores de açúcar', Decimal('15.00'), 1)
ensure_value(g_extra, 'Confeitos especiais', Decimal('8.00'), 2)
ensure_value(g_extra, 'Frutas frescas', Decimal('12.00'), 3)

# Attach groups to bolo products
for bp in [p1, p3]:
    bp.option_groups.set([g_formato, g_tamanho, g_massa, g_recheio, g_cobertura, g_cor, g_topper, g_extra])

# Ingredients
ing_flour, _ = Ingredient.objects.get_or_create(slug='farinha', defaults={'name':'Farinha de trigo','category':'flour','unit':'kg','quantity':Decimal('10.000'),'min_quantity':Decimal('2.000'),'unit_cost':Decimal('8.00'),'supplier':'Atacado A'})
ing_sugar, _ = Ingredient.objects.get_or_create(slug='acucar', defaults={'name':'Açúcar','category':'sugar','unit':'kg','quantity':Decimal('8.000'),'min_quantity':Decimal('1.000'),'unit_cost':Decimal('6.00'),'supplier':'Atacado A'})
ing_choco, _ = Ingredient.objects.get_or_create(slug='chocolate', defaults={'name':'Chocolate em pó','category':'chocolate','unit':'kg','quantity':Decimal('5.000'),'min_quantity':Decimal('1.000'),'unit_cost':Decimal('30.00'),'supplier':'Fornecedor B'})

# Recipes
r1, _ = Recipe.objects.get_or_create(product=p1, defaults={'name':'Receita Bolo Chocolate','yield_quantity':1,'labor_cost':Decimal('15.00'),'packaging_cost':Decimal('5.00'),'is_active':True})
RecipeIngredient.objects.get_or_create(recipe=r1, ingredient=ing_flour, defaults={'quantity':Decimal('0.500')})
RecipeIngredient.objects.get_or_create(recipe=r1, ingredient=ing_sugar, defaults={'quantity':Decimal('0.300')})
RecipeIngredient.objects.get_or_create(recipe=r1, ingredient=ing_choco, defaults={'quantity':Decimal('0.200')})

# Customers
c1, _ = Customer.objects.get_or_create(email='maria@exemplo.com', defaults={'name':'Maria Silva','phone':'(11) 99999-1111','city':'São Paulo','state':'SP','address':'Rua das Flores, 123'})
c2, _ = Customer.objects.get_or_create(email='joao@exemplo.com', defaults={'name':'João Souza','phone':'(11) 99999-2222','city':'São Paulo','state':'SP','address':'Av. Central, 456'})

# Finance
fin_inc, _ = FinanceCategory.objects.get_or_create(name='Vendas', type='income', defaults={'is_active':True})
fin_exp, _ = FinanceCategory.objects.get_or_create(name='Insumos', type='expense', defaults={'is_active':True})
Expense.objects.get_or_create(description='Compra de farinha', defaults={'category':fin_exp,'amount':Decimal('80.00'),'date':timezone.localdate(),'is_paid':True,'supplier':'Atacado A'})
OtherIncome.objects.get_or_create(description='Venda avulsa', defaults={'category':fin_inc,'amount':Decimal('120.00'),'date':timezone.localdate(),'is_received':True})

# Shipping config
sc = ShippingConfig.get_solo()
sc.pickup_enabled = True
sc.delivery_enabled = True
sc.delivery_fee = Decimal('15.00')
sc.free_delivery_above = Decimal('150.00')
sc.pickup_instructions = 'Retirada na loja, das 9h às 18h.'
sc.delivery_instructions = 'Entrega no mesmo dia para pedidos até 12h (consulte).'
sc.save()

# Demo order
if not Order.objects.filter(number__startswith='FM-DEMO').exists():
    order = Order.objects.create(
        number='FM-DEMO-0001',
        source='admin',
        status='confirmed',
        customer=c1,
        customer_name=c1.name,
        email=c1.email,
        phone=c1.phone or '',
        delivery_mode='pickup',
        city=c1.city or '',
        state=c1.state or '',
        desired_date=timezone.localdate(),
        payment_method='pix',
        subtotal=Decimal('85.00'),
        discount=Decimal('0.00'),
        delivery_fee=Decimal('0.00'),
        total=Decimal('85.00'),
    )
    OrderItem.objects.create(order=order, product=p1, product_name=p1.name, quantity=1, unit_price=p1.price, line_total=p1.price)
    pd, _ = ProductionDay.objects.get_or_create(date=timezone.localdate(), defaults={'capacity':10})
    ProductionTask.objects.get_or_create(order=order, order_item=order.items.first(), product=p1, day=pd, quantity=1, defaults={'status':'pending','reference':f'TASK-{order.number}-1'})
    print('Created demo order FM-DEMO-0001')
else:
    print('Demo order exists')

print('Seed done.')
